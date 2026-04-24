"""Chunking strategies.

All chunkers return a flat list of (text, meta) where meta contains at minimum
`ord` (sequence within the document) and any pipeline-specific fields
(e.g. `section`, `question_number`).
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass
class ChunkDraft:
    text: str
    ord: int
    meta: dict


# --- token estimate (cheap heuristic) ---


def _approx_tokens(text: str) -> int:
    # GPT-ish rule of thumb: 1 token ≈ 4 chars of English.
    return max(1, len(text) // 4)


# --- heading-aware chunker for textbooks ---

_HEADING_RE = re.compile(r"^(#{1,4})\s+(.+)$", re.MULTILINE)


def heading_aware_chunks(
    markdown: str, target_tokens: int = 800, overlap_tokens: int = 100
) -> list[ChunkDraft]:
    """Split Markdown by headings, then pack sections into ~target_tokens chunks with overlap."""
    if not markdown.strip():
        return []

    # Split into sections at each heading.
    matches = list(_HEADING_RE.finditer(markdown))
    sections: list[tuple[str, str]] = []  # (heading_path, body)
    stack: list[tuple[int, str]] = []  # (level, title)
    last_end = 0

    def path() -> str:
        return " > ".join(t for _, t in stack)

    if matches and matches[0].start() > 0:
        sections.append(("", markdown[: matches[0].start()]))

    for i, m in enumerate(matches):
        # Update heading stack
        level = len(m.group(1))
        title = m.group(2).strip()
        stack = [(lv, t) for lv, t in stack if lv < level]
        stack.append((level, title))
        body_start = m.end()
        body_end = matches[i + 1].start() if i + 1 < len(matches) else len(markdown)
        body = markdown[body_start:body_end].strip()
        if body:
            sections.append((path(), body))
        last_end = body_end

    if not sections:
        sections = [("", markdown)]

    # Pack sections into chunks up to target_tokens.
    chunks: list[ChunkDraft] = []
    buf_text = ""
    buf_heading = ""
    buf_tokens = 0
    ord_ = 0

    def flush() -> None:
        nonlocal buf_text, buf_heading, buf_tokens, ord_
        if not buf_text.strip():
            return
        chunks.append(
            ChunkDraft(
                text=buf_text.strip(),
                ord=ord_,
                meta={"section": buf_heading},
            )
        )
        ord_ += 1
        # Prepare overlap
        if overlap_tokens > 0 and chunks:
            tail = buf_text[-overlap_tokens * 4 :]
            buf_text = tail
            buf_tokens = _approx_tokens(tail)
        else:
            buf_text = ""
            buf_tokens = 0

    for heading, body in sections:
        # If a single section is huge, split on paragraph breaks.
        for para in re.split(r"\n{2,}", body):
            para = para.strip()
            if not para:
                continue
            t = _approx_tokens(para)
            if buf_tokens + t > target_tokens and buf_text:
                flush()
                buf_heading = heading
            if not buf_heading:
                buf_heading = heading
            buf_text += ("\n\n" if buf_text else "") + para
            buf_tokens += t
    flush()
    return chunks


# --- question-aware chunker for exams / problem sets ---

_QUESTION_RE = re.compile(
    r"^\s*(?:(?:Question|Problem|Q|P)\s*)?(\d{1,3})[\).\s:-]+",
    re.IGNORECASE | re.MULTILINE,
)


def question_aware_chunks(markdown: str) -> list[ChunkDraft]:
    """One chunk per detected numbered question. Falls back to heading-aware."""
    matches = list(_QUESTION_RE.finditer(markdown))
    if len(matches) < 2:
        return heading_aware_chunks(markdown)

    chunks: list[ChunkDraft] = []
    for i, m in enumerate(matches):
        q_num = int(m.group(1))
        start = m.start()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(markdown)
        body = markdown[start:end].strip()
        if body:
            chunks.append(
                ChunkDraft(
                    text=body,
                    ord=i,
                    meta={"question_number": q_num},
                )
            )
    return chunks


# --- timestamped chunker for transcripts ---


def transcript_windows(
    segments: list[dict], window_sec: float = 60.0, overlap_sec: float = 10.0
) -> list[ChunkDraft]:
    """segments: [{start: float, end: float, text: str}, ...].

    Emits ~window_sec-long windows with overlap_sec overlap.
    """
    if not segments:
        return []
    chunks: list[ChunkDraft] = []
    ord_ = 0
    i = 0
    n = len(segments)
    while i < n:
        window_start = segments[i]["start"]
        window_end = window_start + window_sec
        j = i
        texts: list[str] = []
        while j < n and segments[j]["start"] < window_end:
            texts.append(segments[j]["text"])
            j += 1
        if not texts:
            break
        actual_end = segments[j - 1]["end"]
        chunks.append(
            ChunkDraft(
                text=" ".join(t.strip() for t in texts if t),
                ord=ord_,
                meta={"start_sec": float(window_start), "end_sec": float(actual_end)},
            )
        )
        ord_ += 1
        # Advance with overlap
        next_start = window_end - overlap_sec
        while i < n and segments[i]["start"] < next_start:
            i += 1
        if i == j:  # no progress; avoid infinite loop
            i = j
    return chunks
