"""
Document routing logic.

The DocumentRouter inspects a file and decides which processing strategy
to apply.  All routing decisions are made here, before any heavy
processing begins.

Processing strategies:

  NATIVE_DOCLING
      Document has sufficient extractable text.
      Route to Docling without OCR enabled.

  DOCLING_WITH_OCR
      Document appears to be scanned (PDF) or is a direct image.
      Route to Docling with RapidOCR enabled (primary OCR path).

  STANDALONE_OCR
      Used when the OcrConfig explicitly requests the standalone
      PaddleOCR path (STANDALONE_PADDLE backend), regardless of
      text density.

Routing is intentionally deterministic and heuristic-based.
No machine-learning classifier is used here.
"""

from __future__ import annotations

import logging
from enum import Enum
from pathlib import Path

from doc_read.ocr.ocr_config import OcrBackend, OcrConfig
from doc_read.ocr.rasterizer import get_pdf_page_count, get_pdf_page_text
from doc_read.ocr.scan_detector import is_document_scanned
from doc_read.parsing.file_detector import detect_document_type
from doc_read.schemas.document import DocumentType

logger = logging.getLogger(__name__)

# Maximum pages to sample when doing text-density probing.
# Probing all pages of a 500-page PDF would be unnecessarily slow.
_MAX_SAMPLE_PAGES = 10


class ProcessingStrategy(str, Enum):
    """Processing strategy selected by the router for a given document."""

    NATIVE_DOCLING = "native_docling"
    DOCLING_WITH_OCR = "docling_with_ocr"
    STANDALONE_OCR = "standalone_ocr"


class DocumentRouter:
    """
    Decides how a document should be processed.

    Args:
        ocr_config: Controls OCR backend selection and heuristic thresholds.
    """

    def __init__(self, ocr_config: OcrConfig | None = None) -> None:
        self._config = ocr_config or OcrConfig()

    def route(self, file_path: str | Path) -> tuple[ProcessingStrategy, DocumentType]:
        """
        Determine the processing strategy for *file_path*.

        Args:
            file_path: Path to the document.

        Returns:
            (strategy, document_type) tuple.

        Raises:
            FileNotFoundError: if the file does not exist.
            UnsupportedFileTypeError: if the file type is not supported.
        """
        path = Path(file_path)
        doc_type = detect_document_type(path)

        # Explicit override: if the caller configured STANDALONE_PADDLE,
        # always use that for image and PDF inputs.
        if self._config.backend == OcrBackend.STANDALONE_PADDLE and doc_type in (
            DocumentType.PDF,
            DocumentType.IMAGE,
        ):
            logger.info(
                "Router: OcrConfig backend=STANDALONE_PADDLE → STANDALONE_OCR for '%s'",
                path.name,
            )
            return ProcessingStrategy.STANDALONE_OCR, doc_type

        # Image files always need OCR regardless of config.
        if doc_type == DocumentType.IMAGE:
            logger.info("Router: image file → DOCLING_WITH_OCR for '%s'", path.name)
            return ProcessingStrategy.DOCLING_WITH_OCR, doc_type

        # Non-PDF native formats (DOCX, PPTX, etc.) always go through Docling
        # natively — their XML structure is parsed directly, no OCR needed.
        if doc_type != DocumentType.PDF:
            logger.info("Router: %s → NATIVE_DOCLING for '%s'", doc_type.value, path.name)
            return ProcessingStrategy.NATIVE_DOCLING, doc_type

        # PDF: probe text density to decide whether OCR is needed.
        strategy = self._route_pdf(path)
        return strategy, doc_type

    def _route_pdf(self, path: Path) -> ProcessingStrategy:
        """Apply text-density heuristic to a PDF to choose its strategy."""
        try:
            page_count = get_pdf_page_count(path)
        except Exception as exc:
            logger.warning(
                "Router: cannot probe page count of '%s' (%s); defaulting to DOCLING_WITH_OCR",
                path.name,
                exc,
            )
            return ProcessingStrategy.DOCLING_WITH_OCR

        if page_count == 0:
            logger.info("Router: empty PDF '%s' → NATIVE_DOCLING", path.name)
            return ProcessingStrategy.NATIVE_DOCLING

        # Sample up to _MAX_SAMPLE_PAGES pages evenly distributed across the doc.
        sample_count = min(page_count, _MAX_SAMPLE_PAGES)
        step = max(1, page_count // sample_count)
        sample_indices = range(0, page_count, step)

        page_texts: list[str] = []
        for idx in sample_indices:
            text = get_pdf_page_text(path, idx)
            page_texts.append(text)

        if is_document_scanned(
            page_texts,
            threshold=self._config.scanned_threshold,
        ):
            logger.info(
                "Router: '%s' appears scanned → DOCLING_WITH_OCR", path.name
            )
            return ProcessingStrategy.DOCLING_WITH_OCR

        logger.info("Router: '%s' has sufficient text → NATIVE_DOCLING", path.name)
        return ProcessingStrategy.NATIVE_DOCLING
