"""Textbook PDF pipeline: extract (Marker) -> per-page pages rows -> heading-aware chunks -> embed."""

from __future__ import annotations

import tempfile
import uuid

from sqlalchemy.orm import Session

from study_platform.core.models import Document, DocumentStatus, IngestJob, JobStage
from study_platform.core.storage import get_object
from study_platform.ingest.chunking import heading_aware_chunks
from study_platform.ingest.common import embed_and_save_chunks, fail_job, save_pages, set_stage
from study_platform.ingest.pdf_extract import extract_pdf


def run(db: Session, document: Document, job: IngestJob) -> None:
    try:
        set_stage(db, job, JobStage.downloading)
        if not document.original_path:
            raise ValueError("document.original_path is required")
        data = get_object(document.original_path)

        set_stage(db, job, JobStage.extracting)
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=True) as tf:
            tf.write(data)
            tf.flush()
            pages = extract_pdf(tf.name)

        set_stage(db, job, JobStage.chunking, log=f"extracted {len(pages)} pages")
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

        drafts_with_pageid: list[tuple] = []
        global_ord = 0
        for p, page_row in zip(pages, page_rows, strict=True):
            drafts = heading_aware_chunks(p.markdown)
            for d in drafts:
                d.ord = global_ord
                d.meta = {**d.meta, "page_number": p.page_number}
                drafts_with_pageid.append((d, page_row.id))
                global_ord += 1

        set_stage(db, job, JobStage.embedding, log=f"chunks: {len(drafts_with_pageid)}")
        embed_and_save_chunks(db, document, drafts_with_pageid)

        document.status = DocumentStatus.ready
        set_stage(db, job, JobStage.done)
    except Exception as e:  # noqa: BLE001
        fail_job(db, job, repr(e))
        document.status = DocumentStatus.failed
        db.commit()
        raise
