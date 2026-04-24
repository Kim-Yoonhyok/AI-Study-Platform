"""PDF extraction behind a swappable backend: Marker (local) | Mathpix | pypdf fallback.

All backends return a list[PageContent] so downstream chunking is identical.
"""

from __future__ import annotations

from dataclasses import dataclass

from study_platform.config import get_settings


@dataclass
class PageContent:
    page_number: int  # 1-indexed
    markdown: str
    raw_text: str
    meta: dict


def extract_pdf(path: str) -> list[PageContent]:
    mode = get_settings().marker_mode
    if mode == "local":
        try:
            return _extract_with_marker(path)
        except ImportError:
            # Fall back silently if marker isn't installed in this environment.
            return _extract_with_pypdf(path)
    if mode == "mathpix":
        return _extract_with_mathpix(path)
    return _extract_with_pypdf(path)


def _extract_with_pypdf(path: str) -> list[PageContent]:
    """Text-only fallback; no math/figure fidelity."""
    import pypdf

    reader = pypdf.PdfReader(path)
    out: list[PageContent] = []
    for i, page in enumerate(reader.pages, start=1):
        txt = page.extract_text() or ""
        out.append(PageContent(page_number=i, markdown=txt, raw_text=txt, meta={"extractor": "pypdf"}))
    return out


def _extract_with_marker(path: str) -> list[PageContent]:
    """High-fidelity extraction using marker-pdf (OSS). Outputs Markdown with LaTeX."""
    # Lazy import; marker is a heavy optional dep.
    from marker.converters.pdf import PdfConverter  # type: ignore
    from marker.models import create_model_dict  # type: ignore
    from marker.output import text_from_rendered  # type: ignore

    converter = PdfConverter(artifact_dict=create_model_dict())
    rendered = converter(path)
    full_md, _, _images = text_from_rendered(rendered)

    # Marker returns a single markdown blob with page breaks marked as form-feed (\f)
    # in its default output; we split on that if present, else treat as one "page".
    pages_md = full_md.split("\f") if "\f" in full_md else [full_md]
    return [
        PageContent(
            page_number=i + 1,
            markdown=md.strip(),
            raw_text=md.strip(),
            meta={"extractor": "marker"},
        )
        for i, md in enumerate(pages_md)
    ]


def _extract_with_mathpix(path: str) -> list[PageContent]:
    """Placeholder for Mathpix API integration."""
    raise NotImplementedError("Mathpix backend not yet implemented")
