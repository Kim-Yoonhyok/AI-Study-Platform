"""Library router: list documents and fetch a single document (with presigned original URL)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from study_platform.api.deps import Auth, DB
from study_platform.core.models import Document, DocumentKind, DocumentStatus
from study_platform.core.schemas import DocumentOut
from study_platform.core.storage import presign_get

router = APIRouter(prefix="/library", tags=["library"], dependencies=[Auth])


@router.get("", response_model=list[DocumentOut])
def list_documents(
    db: Annotated[Session, DB],
    kind: DocumentKind | None = Query(default=None),
    course_tag: str | None = Query(default=None),
    status_: DocumentStatus | None = Query(default=None, alias="status"),
) -> list[Document]:
    stmt = select(Document).order_by(Document.created_at.desc())
    if kind:
        stmt = stmt.where(Document.kind == kind)
    if course_tag:
        stmt = stmt.where(Document.course_tag == course_tag)
    if status_:
        stmt = stmt.where(Document.status == status_)
    return list(db.scalars(stmt).all())


@router.get("/{document_id}", response_model=DocumentOut)
def get_document(document_id: uuid.UUID, db: Annotated[Session, DB]) -> Document:
    doc = db.get(Document, document_id)
    if doc is None:
        raise HTTPException(404, "Document not found")
    return doc


@router.get("/{document_id}/original-url")
def original_url(document_id: uuid.UUID, db: Annotated[Session, DB]) -> dict:
    doc = db.get(Document, document_id)
    if doc is None or not doc.original_path:
        raise HTTPException(404, "No original file for this document")
    return {"url": presign_get(doc.original_path)}
