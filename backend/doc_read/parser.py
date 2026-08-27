"""
Docling wrapper for digital-native documents: DOCX/PPTX/XLSX, and PDFs that
carry a real text layer. Docling preserves structure (headings, tables,
reading order) far better than a raw text dump, which matters when the
output later has to become a Word/PPT/Excel deliverable with a similar
structure.

Runs fully on-device — Docling does its own layout parsing locally, no
external calls.
"""

from dataclasses import dataclass
from typing import Any, Dict, List

try:
    from docling.document_converter import DocumentConverter
except ImportError:
    DocumentConverter = None  # lets this module be imported before docling is installed


@dataclass
class DoclingResult:
    text: str
    tables: List[dict]
    text_density: float
    has_diagrams: bool
    raw: Dict[str, Any]


def run_docling(file_path: str) -> DoclingResult:
    if DocumentConverter is None:
        raise RuntimeError(
            "docling is not installed in this environment. "
            "Install it as part of the offline model bundle."
        )

    converter = DocumentConverter()
    result = converter.convert(file_path)
    doc = result.document

    text = doc.export_to_markdown()
    tables = [t.export_to_dataframe().to_dict() for t in (doc.tables or [])]

    num_pages = max(len(doc.pages), 1)
    # rough heuristic: ~3000 chars/page is a "normal" dense text page
    text_density = min(len(text) / (num_pages * 3000), 1.0)
    has_diagrams = bool(getattr(doc, "pictures", None))

    return DoclingResult(
        text=text,
        tables=tables,
        text_density=text_density,
        has_diagrams=has_diagrams,
        raw={"num_pages": num_pages},
    )
