"""Dispatch an ingest job to the right pipeline based on Document.kind."""

from __future__ import annotations

from sqlalchemy.orm import Session

from study_platform.core.models import Document, DocumentKind, IngestJob
from study_platform.ingest import pdf_exam, pdf_slides, pdf_textbook, youtube

_PIPELINES = {
    DocumentKind.textbook: pdf_textbook.run,
    DocumentKind.slides: pdf_slides.run,
    DocumentKind.exam: pdf_exam.run,
    DocumentKind.youtube: youtube.run,
}


def run_pipeline(db: Session, document: Document, job: IngestJob) -> None:
    fn = _PIPELINES.get(document.kind)
    if fn is None:
        raise ValueError(f"No pipeline for kind={document.kind}")
    fn(db, document, job)
