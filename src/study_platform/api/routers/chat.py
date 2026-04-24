"""Chat router: retrieve sources, ask Claude with [S#] citation contract, resolve tags."""

from __future__ import annotations

import re
import uuid
from typing import Annotated

from anthropic import Anthropic
from fastapi import APIRouter, HTTPException
from sqlalchemy.orm import Session

from study_platform.api.deps import Auth, DB
from study_platform.config import get_settings
from study_platform.core.models import Chat, Message
from study_platform.core.prompts import SYSTEM_CHAT, SYSTEM_PROBLEM_SET, format_sources
from study_platform.core.retrieval import Retrieved, hybrid_search
from study_platform.core.schemas import ChatRequest, ChatResponse, Citation

router = APIRouter(prefix="/chat", tags=["chat"], dependencies=[Auth])


_TAG_RE = re.compile(r"\[S(\d+)\]")


def _resolve_citations(content: str, retrieved: list[Retrieved]) -> list[Citation]:
    citations: list[Citation] = []
    seen: set[int] = set()
    for m in _TAG_RE.finditer(content):
        idx = int(m.group(1))
        if idx in seen or idx < 1 or idx > len(retrieved):
            continue
        seen.add(idx)
        r = retrieved[idx - 1]
        citations.append(
            Citation(
                tag=f"S{idx}",
                doc_id=r.document_id,
                chunk_id=r.chunk_id,
                page=r.meta.get("page_number"),
                start_sec=r.meta.get("start_sec"),
                end_sec=r.meta.get("end_sec"),
                title=r.meta.get("title", "Untitled"),
                kind=r.meta.get("kind"),
            )
        )
    return citations


@router.post("", response_model=ChatResponse)
def chat(payload: ChatRequest, db: Annotated[Session, DB]) -> ChatResponse:
    settings = get_settings()
    if not settings.anthropic_api_key:
        raise HTTPException(503, "ANTHROPIC_API_KEY not configured")

    # Resolve or create chat.
    chat_row: Chat | None = None
    if payload.chat_id is not None:
        chat_row = db.get(Chat, payload.chat_id)
    if chat_row is None:
        chat_row = Chat(
            title=payload.message[:120],
            scope_document_ids=[str(d) for d in payload.scope_document_ids],
            scope_course_tag=payload.scope_course_tag,
        )
        db.add(chat_row)
        db.flush()

    # Persist user message.
    db.add(Message(chat_id=chat_row.id, role="user", content=payload.message, citations=[]))
    db.flush()

    # Retrieve.
    retrieved = hybrid_search(
        db,
        query=payload.message,
        top_k=8,
        candidate_k=24,
        document_ids=payload.scope_document_ids or None,
        course_tag=payload.scope_course_tag,
    )

    sources_text = format_sources(retrieved)
    template = SYSTEM_PROBLEM_SET if payload.mode == "problem_set" else SYSTEM_CHAT
    system = template.format(sources=sources_text or "(no sources retrieved)")

    client = Anthropic(api_key=settings.anthropic_api_key)
    # Include brief prior turns for context (last 10).
    prior = (
        db.query(Message)
        .filter(Message.chat_id == chat_row.id)
        .order_by(Message.created_at.asc())
        .all()[-10:]
    )
    messages = [{"role": m.role, "content": m.content} for m in prior if m.role in ("user", "assistant")]
    if not messages:
        messages = [{"role": "user", "content": payload.message}]

    resp = client.messages.create(
        model=settings.anthropic_model,
        max_tokens=2048,
        system=system,
        messages=messages,
    )
    content = "".join(block.text for block in resp.content if getattr(block, "type", None) == "text")

    citations = _resolve_citations(content, retrieved)

    msg = Message(
        chat_id=chat_row.id,
        role="assistant",
        content=content,
        citations=[c.model_dump(mode="json") for c in citations],
    )
    db.add(msg)
    db.commit()
    db.refresh(msg)

    return ChatResponse(
        chat_id=chat_row.id,
        message_id=msg.id,
        content=content,
        citations=citations,
    )
