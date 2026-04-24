"""Celery tasks."""

from __future__ import annotations

import uuid

from study_platform.core.db import SessionLocal
from study_platform.core.models import Document, DocumentStatus, IngestJob
from study_platform.ingest.dispatcher import run_pipeline
from study_platform.worker.celery_app import celery_app


@celery_app.task(name="ingest.run", bind=True, max_retries=0)
def ingest_run(self, job_id: str) -> str:  # noqa: ARG001
    with SessionLocal() as db:
        job = db.get(IngestJob, uuid.UUID(job_id))
        if job is None:
            return "job_not_found"
        document = db.get(Document, job.document_id)
        if document is None:
            return "document_not_found"
        document.status = DocumentStatus.ingesting
        db.commit()
        run_pipeline(db, document, job)
        return "ok"
