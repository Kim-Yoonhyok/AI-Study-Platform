"""Common helpers for ingestion pipelines: persistence, embedding, job-status updates."""

from __future__ import annotations

import uuid
from collections.abc import Iterable

from sqlalchemy.orm import Session

from study_platform.core.embeddings import get_embedding_provider
from study_platform.core.models import Chunk, Document, IngestJob, JobStage, Page
from study_platform.ingest.chunking import ChunkDraft


def set_stage(db: Session, job: IngestJob, stage: JobStage, log: str | None = None) -> None:
    job.stage = stage
    if log:
        logs = list(job.logs or [])
        logs.append({"stage": stage.value, "msg": log})
        job.logs = logs
    db.commit()


def fail_job(db: Session, job: IngestJob, err: str) -> None:
    job.stage = JobStage.failed
    job.error = err
    db.commit()


def save_pages(
    db: Session,
    document: Document,
    pages: Iterable[dict],
) -> list[Page]:
    """pages: [{page_number|start_sec|end_sec, raw_text?, rendered_md?, meta?}]."""
    rows: list[Page] = []
    for p in pages:
        page = Page(
            document_id=document.id,
            page_number=p.get("page_number"),
            start_sec=p.get("start_sec"),
            end_sec=p.get("end_sec"),
            raw_text=p.get("raw_text"),
            rendered_md=p.get("rendered_md"),
            meta=p.get("meta") or {},
        )
        db.add(page)
        rows.append(page)
    db.flush()
    return rows


def embed_and_save_chunks(
    db: Session,
    document: Document,
    drafts: list[tuple[ChunkDraft, uuid.UUID | None]],
    batch_size: int = 64,
) -> int:
    """drafts: list of (ChunkDraft, page_id_or_None). Embeds in batches and upserts."""
    if not drafts:
        return 0
    embedder = get_embedding_provider()
    texts = [d.text for d, _ in drafts]

    vectors: list[list[float]] = []
    for i in range(0, len(texts), batch_size):
        batch = texts[i : i + batch_size]
        vectors.extend(embedder.embed(batch, input_type="document"))

    for (draft, page_id), vec in zip(drafts, vectors, strict=True):
        db.add(
            Chunk(
                document_id=document.id,
                page_id=page_id,
                ord=draft.ord,
                text=draft.text,
                token_count=max(1, len(draft.text) // 4),
                embedding=vec,
                meta=draft.meta,
            )
        )
    db.commit()
    return len(drafts)
