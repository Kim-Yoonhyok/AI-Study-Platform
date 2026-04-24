"""Job status router."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from study_platform.api.deps import Auth, DB
from study_platform.core.models import IngestJob
from study_platform.core.schemas import JobOut

router = APIRouter(prefix="/jobs", tags=["jobs"], dependencies=[Auth])


@router.get("/{job_id}", response_model=JobOut)
def get_job(job_id: uuid.UUID, db: Annotated[Session, DB]) -> IngestJob:
    job = db.get(IngestJob, job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    return job


@router.get("/by-document/{document_id}", response_model=list[JobOut])
def jobs_by_document(document_id: uuid.UUID, db: Annotated[Session, DB]) -> list[IngestJob]:
    stmt = (
        select(IngestJob)
        .where(IngestJob.document_id == document_id)
        .order_by(IngestJob.created_at.desc())
    )
    return list(db.scalars(stmt).all())
