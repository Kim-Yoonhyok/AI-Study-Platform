"""Pydantic schemas for API requests/responses."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from study_platform.core.models import DocumentKind, DocumentStatus, JobStage


class DocumentOut(BaseModel):
    id: uuid.UUID
    kind: DocumentKind
    title: str
    course_tag: str | None
    status: DocumentStatus
    source_uri: str | None
    created_at: datetime
    metadata: dict = Field(default_factory=dict)

    model_config = {"from_attributes": True}


class UploadPdfResponse(BaseModel):
    document_id: uuid.UUID
    job_id: uuid.UUID


class UploadYouTubeRequest(BaseModel):
    url: str
    title: str | None = None
    course_tag: str | None = None


class JobOut(BaseModel):
    id: uuid.UUID
    document_id: uuid.UUID
    stage: JobStage
    error: str | None
    updated_at: datetime

    model_config = {"from_attributes": True}


class Citation(BaseModel):
    tag: str  # e.g. "S1"
    doc_id: uuid.UUID
    chunk_id: uuid.UUID
    page: int | None = None
    start_sec: float | None = None
    end_sec: float | None = None
    title: str
    kind: DocumentKind


class ChatRequest(BaseModel):
    chat_id: uuid.UUID | None = None
    message: str
    scope_document_ids: list[uuid.UUID] = Field(default_factory=list)
    scope_course_tag: str | None = None
    mode: Literal["chat", "problem_set"] = "chat"


class ChatResponse(BaseModel):
    chat_id: uuid.UUID
    message_id: uuid.UUID
    content: str
    citations: list[Citation]
