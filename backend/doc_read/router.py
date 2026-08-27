"""
Regex-based classification of an incoming file into one of the
DocumentCategory buckets defined in state.py.

This mirrors the top-level orchestrator's regex router (same tech-stack
choice: cheap, deterministic, auditable, no extra model call just to decide
"what kind of file is this"). Extensions are checked first; PDFs are
ambiguous by extension alone, so they get a cheap Docling probe to measure
text density before being bucketed.
"""

import re
from pathlib import Path

DIGITAL_TEXT_EXT = re.compile(r"\.(docx|doc|pptx|ppt|xlsx|xls|txt|md|rtf|csv)$", re.IGNORECASE)
PDF_EXT = re.compile(r"\.pdf$", re.IGNORECASE)
IMAGE_EXT = re.compile(r"\.(png|jpe?g|tiff?|bmp|webp)$", re.IGNORECASE)

# filename hints that a photo/PDF is an engineering drawing rather than a
# scanned text page — cheap first pass before falling back to the VLM itself
DRAWING_HINT = re.compile(
    r"(p[\s_-]?&?[\s_-]?id|isometric|iso[\s_-]?dwg|gad|layout|schematic|"
    r"nameplate|elevation|datasheet[\s_-]?drg)",
    re.IGNORECASE,
)


def classify_by_path(file_path: str) -> str:
    """First-pass classification from filename/extension alone."""
    name = Path(file_path).name

    if IMAGE_EXT.search(name):
        return "visual" if DRAWING_HINT.search(name) else "scanned"

    if PDF_EXT.search(name):
        return "pdf_unknown"  # resolved by refine_pdf_classification()

    if DIGITAL_TEXT_EXT.search(name):
        return "digital_text"

    return "unknown"


def refine_pdf_classification(text_density: float, has_diagrams: bool) -> str:
    """
    Second-pass classification for PDFs, using signal from a cheap Docling
    probe run once during classify_node (the same probe result is reused
    downstream so Docling never runs twice on the same file).

    text_density: rough chars-per-page ratio from parser.run_docling().
    has_diagrams: whether Docling detected embedded images/figures.
    """
    if has_diagrams and text_density < 0.15:
        return "visual"
    if text_density < 0.05:
        return "scanned"
    if has_diagrams:
        return "mixed"
    return "digital_text"
