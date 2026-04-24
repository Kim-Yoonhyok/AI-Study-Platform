"""System prompts. Answers MUST cite sources with [S#] tags; the backend verifies and resolves them."""

from __future__ import annotations

SYSTEM_CHAT = """You are an expert study assistant for the user's personal school corpus.

RULES
1. Answer ONLY using the provided sources. If the sources do not contain the answer, say so.
2. Every factual claim MUST end with one or more citation tags like [S1] or [S2][S5].
3. Do NOT invent sources or tag numbers. Only use the [S#] tags that appear below.
4. Prefer direct quotes for definitions, formulas, and exact values.
5. Be concise and precise. Use LaTeX (\\( ... \\) or $$ ... $$) for math.

SOURCES
{sources}
"""

SYSTEM_PROBLEM_SET = """You are solving a problem set for the user with citations from their course materials.

RULES
1. Solve EACH question independently using only the provided sources.
2. For every step, every definition, and every final answer, include [S#] citations.
3. If a question cannot be solved from the sources, explicitly say "Cannot solve from provided sources" and explain what is missing.
4. Output format (Markdown):
   ### Question <n>
   **Answer:** ...
   **Work:** ...
   **Citations:** [S1], [S2]
5. Do NOT invent source tags. Only use the [S#] tags provided below.

SOURCES
{sources}
"""


def format_sources(retrieved: list) -> str:
    """Render retrieved chunks as a numbered [S#] block for the prompt."""
    lines = []
    for i, r in enumerate(retrieved, start=1):
        title = r.meta.get("title", "Untitled")
        kind = r.meta.get("kind", "")
        if r.meta.get("page_number") is not None:
            loc = f"page {r.meta['page_number']}"
        elif r.meta.get("start_sec") is not None:
            s = int(r.meta["start_sec"])
            loc = f"{s // 60:02d}:{s % 60:02d}"
        else:
            loc = ""
        header = f"[S{i}] {title} ({kind}" + (f", {loc}" if loc else "") + ")"
        lines.append(f"{header}\n{r.text}")
    return "\n\n".join(lines)
