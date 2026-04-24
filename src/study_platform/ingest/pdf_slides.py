"""Slide deck PDF pipeline: one chunk per slide (page)."""

from __future__ import annotations

import tempfile

from sqlalchemy.orm import Session

from study_platform.core.models import Document, DocumentStatus, IngestJob, JobStage
from study_platform.core.storage import get_object
from study_platform.ingest.chunking import ChunkDraft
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

        set_stage(db, job, JobStage.chunking, log=f"slides: {len(pages)}")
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

        drafts_with_pageid = []
        for i, (p, page_row) in enumerate(zip(pages, page_rows, strict=True)):
            if not p.markdown.strip():
                continue
            draft = ChunkDraft(
                text=p.markdown,
                ord=i,
                meta={"page_number": p.page_number, "slide_number": p.page_number},
            )
            drafts_with_pageid.append((draft, page_row.id))

        set_stage(db, job, JobStage.embedding, log=f"chunks: {len(drafts_with_pageid)}")
        embed_and_save_chunks(db, document, drafts_with_pageid)

        document.status = DocumentStatus.ready
        set_stage(db, job, JobStage.done)
    except Exception as e:  # noqa: BLE001
        fail_job(db, job, repr(e))
        document.status = DocumentStatus.failed
        db.commit()
        raise
