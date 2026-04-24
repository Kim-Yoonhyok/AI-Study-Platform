"""Exam / problem-set PDF pipeline: question-aware chunks keyed by question_number."""

from __future__ import annotations

import tempfile

from sqlalchemy.orm import Session

from study_platform.core.models import Document, DocumentStatus, IngestJob, JobStage
from study_platform.core.storage import get_object
from study_platform.ingest.chunking import question_aware_chunks
from study_platform.ingest.common import embed_and_save_chunks, fail_job, save_pages, set_stage
from study_platform.ingest.pdf_extract import extract_pdf


def run(db: Session, document: Document, job: IngestJob) -> None:
    try:
        set_stage(db, job, JobStage.downloading)
        data = get_object(document.original_path)  # type: ignore[arg-type]

        set_stage(db, job, JobStage.extracting)
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=True) as tf:
            tf.write(data)
            tf.flush()
            pages = extract_pdf(tf.name)

        # Concatenate all pages for question detection (questions may span pages).
        full_md = "\n\n".join(p.markdown for p in pages)
        page_rows = save_pages(
            db,
            document,
            [
                {
                    "page_number": p.page_number,
                    "raw_text": p.raw_text,
                    "rendered_md": p.markdown,
                    "meta": p.meta,
                }
                for p in pages
            ],
        )

        set_stage(db, job, JobStage.chunking)
        drafts = question_aware_chunks(full_md)

        # Best-effort: attribute each question chunk to the page where it starts.
        # We locate the first page whose markdown contains the chunk's first ~80 chars.
        def find_page_id(text: str):
            probe = text[:80].strip()
            for p, row in zip(pages, page_rows, strict=True):
                if probe and probe in p.markdown:
                    return row.id
            return None

        drafts_with_pageid = [(d, find_page_id(d.text)) for d in drafts]

        set_stage(db, job, JobStage.embedding, log=f"questions: {len(drafts)}")
        embed_and_save_chunks(db, document, drafts_with_pageid)

        meta = dict(document.meta or {})
        meta["question_count"] = sum(1 for d in drafts if d.meta.get("question_number") is not None)
        document.meta = meta
        document.status = DocumentStatus.ready
        set_stage(db, job, JobStage.done)
    except Exception as e:  # noqa: BLE001
        fail_job(db, job, repr(e))
        document.status = DocumentStatus.failed
        db.commit()
        raise
