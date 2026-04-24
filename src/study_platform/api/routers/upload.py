"""Upload router: accepts PDFs and YouTube links, creates a Document + IngestJob, enqueues work."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from study_platform.api.deps import Auth, DB
from study_platform.core.models import (
    Document,
    DocumentKind,
    DocumentStatus,
    IngestJob,
    JobStage,
)
from study_platform.core.schemas import UploadPdfResponse, UploadYouTubeRequest
from study_platform.core.storage import put_object
from study_platform.worker.tasks import ingest_run

router = APIRouter(prefix="/upload", tags=["upload"], dependencies=[Auth])

_PDF_KINDS = {DocumentKind.textbook, DocumentKind.slides, DocumentKind.exam}


@router.post("/pdf", response_model=UploadPdfResponse)
async def upload_pdf(
    db: Annotated[Session, DB],
    file: Annotated[UploadFile, File(...)],
    kind: Annotated[DocumentKind, Form(...)],
    title: Annotated[str | None, Form()] = None,
    course_tag: Annotated[str | None, Form()] = None,
) -> UploadPdfResponse:
    if kind not in _PDF_KINDS:
        raise HTTPException(400, f"kind must be one of {[k.value for k in _PDF_KINDS]}")
    if file.content_type not in {"application/pdf", "application/octet-stream"}:
        raise HTTPException(400, "File must be a PDF")

    body = await file.read()
    doc_id = uuid.uuid4()
    key = f"documents/{doc_id}/{file.filename or 'upload.pdf'}"
    put_object(key, body, content_type="application/pdf")

    doc = Document(
        id=doc_id,
        kind=kind,
        title=title or (file.filename or "Untitled"),
        course_tag=course_tag,
        original_path=key,
        status=DocumentStatus.pending,
        meta={"filename": file.filename, "size_bytes": len(body)},
    )
    db.add(doc)
    job = IngestJob(document_id=doc.id, stage=JobStage.queued)
    db.add(job)
    db.commit()
    db.refresh(job)

    ingest_run.delay(str(job.id))
    return UploadPdfResponse(document_id=doc.id, job_id=job.id)


@router.post("/youtube", response_model=UploadPdfResponse)
def upload_youtube(
    db: Annotated[Session, DB],
    payload: UploadYouTubeRequest,
) -> UploadPdfResponse:
    doc = Document(
        kind=DocumentKind.youtube,
        title=payload.title or payload.url,
        course_tag=payload.course_tag,
        source_uri=payload.url,
        status=DocumentStatus.pending,
    )
    db.add(doc)
    db.flush()
    job = IngestJob(document_id=doc.id, stage=JobStage.queued)
    db.add(job)
    db.commit()
    db.refresh(job)

    ingest_run.delay(str(job.id))
    return UploadPdfResponse(document_id=doc.id, job_id=job.id)
