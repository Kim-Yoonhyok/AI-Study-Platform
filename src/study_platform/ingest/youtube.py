"""YouTube pipeline: official captions -> Whisper fallback -> timestamped chunks."""

from __future__ import annotations

import os
import re
import tempfile

from sqlalchemy.orm import Session

from study_platform.config import get_settings
from study_platform.core.models import Document, DocumentStatus, IngestJob, JobStage
from study_platform.ingest.chunking import transcript_windows
from study_platform.ingest.common import embed_and_save_chunks, fail_job, save_pages, set_stage

_YOUTUBE_ID_RE = re.compile(
    r"(?:v=|youtu\.be/|shorts/|embed/)([A-Za-z0-9_-]{11})"
)


def extract_video_id(url: str) -> str:
    m = _YOUTUBE_ID_RE.search(url)
    if not m:
        raise ValueError(f"Could not parse YouTube video ID from: {url}")
    return m.group(1)


def _try_official_captions(video_id: str) -> list[dict] | None:
    try:
        from youtube_transcript_api import YouTubeTranscriptApi
    except ImportError:
        return None
    try:
        raw = YouTubeTranscriptApi.get_transcript(video_id)
    except Exception:  # noqa: BLE001
        return None
    # raw: [{text, start, duration}]
    return [
        {"start": float(r["start"]), "end": float(r["start"]) + float(r["duration"]), "text": r["text"]}
        for r in raw
    ]


def _whisper_transcribe(video_id: str) -> list[dict]:
    """Download audio with yt-dlp, transcribe with faster-whisper."""
    from faster_whisper import WhisperModel  # type: ignore
    import yt_dlp  # type: ignore

    with tempfile.TemporaryDirectory() as tmpd:
        audio_path = os.path.join(tmpd, f"{video_id}.m4a")
        ydl_opts = {
            "format": "bestaudio/best",
            "outtmpl": audio_path.replace(".m4a", ".%(ext)s"),
            "postprocessors": [{"key": "FFmpegExtractAudio", "preferredcodec": "m4a"}],
            "quiet": True,
            "noplaylist": True,
        }
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([f"https://www.youtube.com/watch?v={video_id}"])
        # ffmpeg postprocess writes .m4a alongside; locate it.
        for fn in os.listdir(tmpd):
            if fn.startswith(video_id):
                audio_path = os.path.join(tmpd, fn)
                break

        model_name = get_settings().whisper_model
        model = WhisperModel(model_name, device="cpu", compute_type="int8")
        segments, _info = model.transcribe(audio_path, vad_filter=True)
        return [
            {"start": float(s.start), "end": float(s.end), "text": s.text}
            for s in segments
        ]


def run(db: Session, document: Document, job: IngestJob) -> None:
    try:
        if not document.source_uri:
            raise ValueError("YouTube document requires source_uri")
        video_id = extract_video_id(document.source_uri)

        set_stage(db, job, JobStage.downloading)
        segments = _try_official_captions(video_id)
        if not segments:
            set_stage(db, job, JobStage.extracting, log="no captions; falling back to whisper")
            segments = _whisper_transcribe(video_id)

        if not segments:
            raise RuntimeError("Transcription produced no segments")

        set_stage(db, job, JobStage.chunking, log=f"segments: {len(segments)}")
        drafts = transcript_windows(segments)

        # One page-row per chunk window (keeps citation data structurally identical to PDFs).
        page_payload = [
            {
                "start_sec": d.meta["start_sec"],
                "end_sec": d.meta["end_sec"],
                "raw_text": d.text,
                "rendered_md": d.text,
                "meta": {"video_id": video_id},
            }
            for d in drafts
        ]
        page_rows = save_pages(db, document, page_payload)
        drafts_with_pageid = list(zip(drafts, [p.id for p in page_rows], strict=True))

        set_stage(db, job, JobStage.embedding)
        embed_and_save_chunks(db, document, drafts_with_pageid)

        meta = dict(document.meta or {})
        meta["video_id"] = video_id
        meta["duration_sec"] = float(segments[-1]["end"]) if segments else 0.0
        document.meta = meta
        document.status = DocumentStatus.ready
        set_stage(db, job, JobStage.done)
    except Exception as e:  # noqa: BLE001
        fail_job(db, job, repr(e))
        document.status = DocumentStatus.failed
        db.commit()
        raise
