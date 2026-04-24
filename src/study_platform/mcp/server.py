"""MCP server exposing the corpus to Claude Desktop / claude.ai connectors.

Tools:
- list_documents(kind?, course_tag?): Document summaries.
- search_corpus(query, doc_ids?, k?): Retrieve top-k chunks with citations.
- get_chunk(chunk_id): Full text of a specific chunk.
- get_page(document_id, page_number): Rendered markdown of a page.
"""

from __future__ import annotations

import uuid

from fastmcp import FastMCP
from sqlalchemy import select

from study_platform.core.db import SessionLocal
from study_platform.core.models import Chunk, Document, DocumentKind, Page
from study_platform.core.retrieval import hybrid_search

mcp = FastMCP("study-platform")


@mcp.tool()
def list_documents(kind: str | None = None, course_tag: str | None = None) -> list[dict]:
    """List ingested documents, optionally filtered by kind or course_tag."""
    with SessionLocal() as db:
        stmt = select(Document).order_by(Document.created_at.desc())
        if kind:
            stmt = stmt.where(Document.kind == DocumentKind(kind))
        if course_tag:
            stmt = stmt.where(Document.course_tag == course_tag)
        return [
            {
                "id": str(d.id),
                "title": d.title,
                "kind": d.kind.value,
                "course_tag": d.course_tag,
                "status": d.status.value,
            }
            for d in db.scalars(stmt).all()
        ]


@mcp.tool()
def search_corpus(
    query: str,
    doc_ids: list[str] | None = None,
    k: int = 6,
) -> list[dict]:
    """Hybrid search the corpus. Returns chunks with a citation tag and locator."""
    parsed_ids = [uuid.UUID(d) for d in doc_ids] if doc_ids else None
    with SessionLocal() as db:
        results = hybrid_search(db, query=query, top_k=k, document_ids=parsed_ids)
        return [
            {
                "tag": f"S{i}",
                "chunk_id": str(r.chunk_id),
                "document_id": str(r.document_id),
                "title": r.meta.get("title"),
                "kind": r.meta.get("kind"),
                "page_number": r.meta.get("page_number"),
                "start_sec": r.meta.get("start_sec"),
                "end_sec": r.meta.get("end_sec"),
                "text": r.text,
                "score": r.score,
            }
            for i, r in enumerate(results, start=1)
        ]


@mcp.tool()
def get_chunk(chunk_id: str) -> dict:
    """Fetch the full text of a specific chunk."""
    with SessionLocal() as db:
        c = db.get(Chunk, uuid.UUID(chunk_id))
        if c is None:
            return {"error": "not_found"}
        return {
            "id": str(c.id),
            "document_id": str(c.document_id),
            "page_id": str(c.page_id) if c.page_id else None,
            "text": c.text,
            "metadata": c.meta,
        }


@mcp.tool()
def get_page(document_id: str, page_number: int) -> dict:
    """Fetch a page's rendered markdown."""
    with SessionLocal() as db:
        stmt = select(Page).where(
            Page.document_id == uuid.UUID(document_id),
            Page.page_number == page_number,
        )
        p = db.scalars(stmt).first()
        if p is None:
            return {"error": "not_found"}
        return {
            "document_id": str(p.document_id),
            "page_number": p.page_number,
            "rendered_md": p.rendered_md,
        }


def run() -> None:
    """Entry point for `study-mcp` (stdio transport for Claude Desktop)."""
    mcp.run()


if __name__ == "__main__":
    run()
