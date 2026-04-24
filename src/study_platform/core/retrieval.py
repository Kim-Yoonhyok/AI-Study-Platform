"""Hybrid retrieval: pgvector cosine + Postgres FTS, fused with RRF, optionally reranked."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import bindparam, text
from sqlalchemy.orm import Session

from study_platform.core.embeddings import get_embedding_provider, get_reranker


@dataclass
class Retrieved:
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    page_id: uuid.UUID | None
    text: str
    score: float
    meta: dict


def _rrf(ranked_lists: list[list[uuid.UUID]], k: int = 60) -> dict[uuid.UUID, float]:
    """Reciprocal Rank Fusion."""
    scores: dict[uuid.UUID, float] = {}
    for ranked in ranked_lists:
        for rank, cid in enumerate(ranked, start=1):
            scores[cid] = scores.get(cid, 0.0) + 1.0 / (k + rank)
    return scores


def hybrid_search(
    db: Session,
    query: str,
    top_k: int = 8,
    candidate_k: int = 20,
    document_ids: list[uuid.UUID] | None = None,
    course_tag: str | None = None,
    rerank: bool = True,
) -> list[Retrieved]:
    """Retrieve chunks using vector + FTS + RRF, with optional reranking."""

    embedder = get_embedding_provider()
    [qvec] = embedder.embed([query], input_type="query")

    scope_clauses = []
    params: dict = {"qvec": qvec, "q": query, "k": candidate_k}
    if document_ids:
        scope_clauses.append("c.document_id = ANY(:doc_ids)")
        params["doc_ids"] = [str(d) for d in document_ids]
    if course_tag:
        scope_clauses.append("d.course_tag = :course_tag")
        params["course_tag"] = course_tag
    scope_sql = (" AND " + " AND ".join(scope_clauses)) if scope_clauses else ""

    vec_sql = text(
        f"""
        SELECT c.id
        FROM chunks c
        JOIN documents d ON d.id = c.document_id
        WHERE c.embedding IS NOT NULL {scope_sql}
        ORDER BY c.embedding <=> CAST(:qvec AS vector)
        LIMIT :k
        """
    ).bindparams(bindparam("doc_ids", expanding=False))

    fts_sql = text(
        f"""
        SELECT c.id
        FROM chunks c
        JOIN documents d ON d.id = c.document_id
        WHERE to_tsvector('english', c.text) @@ plainto_tsquery('english', :q) {scope_sql}
        ORDER BY ts_rank(to_tsvector('english', c.text), plainto_tsquery('english', :q)) DESC
        LIMIT :k
        """
    )

    vec_ids = [row[0] for row in db.execute(vec_sql, params).all()]
    fts_ids = [row[0] for row in db.execute(fts_sql, params).all()]

    fused = _rrf([vec_ids, fts_ids])
    if not fused:
        return []

    # Load candidate chunks, sorted by fused score.
    ordered_ids = sorted(fused.keys(), key=lambda c: fused[c], reverse=True)[: candidate_k]
    rows = db.execute(
        text(
            """
            SELECT c.id, c.document_id, c.page_id, c.text, c.metadata,
                   p.page_number, p.start_sec, p.end_sec,
                   d.title, d.kind
            FROM chunks c
            LEFT JOIN pages p ON p.id = c.page_id
            JOIN documents d ON d.id = c.document_id
            WHERE c.id = ANY(:ids)
            """
        ),
        {"ids": [str(i) for i in ordered_ids]},
    ).mappings().all()
    by_id = {r["id"]: r for r in rows}

    candidates: list[Retrieved] = []
    for cid in ordered_ids:
        r = by_id.get(cid)
        if not r:
            continue
        meta = dict(r["metadata"] or {})
        meta.update(
            {
                "page_number": r["page_number"],
                "start_sec": r["start_sec"],
                "end_sec": r["end_sec"],
                "title": r["title"],
                "kind": r["kind"],
            }
        )
        candidates.append(
            Retrieved(
                chunk_id=r["id"],
                document_id=r["document_id"],
                page_id=r["page_id"],
                text=r["text"],
                score=fused[cid],
                meta=meta,
            )
        )

    if rerank and len(candidates) > top_k:
        reranker = get_reranker()
        if reranker is not None:
            order = reranker.rerank(query, [c.text for c in candidates], top_k=top_k)
            return [
                Retrieved(
                    chunk_id=candidates[i].chunk_id,
                    document_id=candidates[i].document_id,
                    page_id=candidates[i].page_id,
                    text=candidates[i].text,
                    score=score,
                    meta=candidates[i].meta,
                )
                for i, score in order
            ]

    return candidates[:top_k]
