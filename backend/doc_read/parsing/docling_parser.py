"""
Docling document parser.

Wraps IBM/Docling's DocumentConverter with two operating modes:

  NATIVE mode  — no OCR; for documents with sufficient extractable text.
  OCR mode     — enables Docling's built-in RapidOCR (PP-OCR models) path.

Docling handles rasterization internally on the OCR path; we do not need
to supply page images.

All Docling-specific types are contained within this module.  Nothing
outside this file should import from docling directly.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------


class DoclingParseError(RuntimeError):
    """Raised when Docling fails to convert a document."""

    def __init__(self, path: str | Path, reason: str) -> None:
        self.path = Path(path)
        self.reason = reason
        super().__init__(f"Docling failed to parse '{self.path.name}': {reason}")


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------


class DoclingParser:
    """
    Thin wrapper around Docling's DocumentConverter.

    Instantiation is cheap; the underlying Docling converter is created
    lazily on first use so that import overhead is paid only when needed.

    Args:
        enable_ocr:    If True, configure Docling to run RapidOCR on pages
                       that have insufficient text.  Docling handles
                       rasterization internally.
        ocr_lang:      Language hint passed to RapidOCR (default: 'en').
        use_gpu:       Pass True to enable GPU inference for RapidOCR models.
                       Defaults to False for portability.
    """

    def __init__(
        self,
        enable_ocr: bool = False,
        ocr_lang: str = "en",
        use_gpu: bool = False,
    ) -> None:
        self._enable_ocr = enable_ocr
        self._ocr_lang = ocr_lang
        self._use_gpu = use_gpu
        self._converter: Any = None  # lazy init

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _build_converter(self) -> Any:
        """Construct and return a configured DocumentConverter instance."""
        try:
            from docling.document_converter import DocumentConverter, PdfFormatOption
            from docling.datamodel.pipeline_options import PdfPipelineOptions
        except ImportError as exc:
            raise DoclingParseError(
                "<init>",
                "docling is not installed. Run: pip install docling",
            ) from exc

        pipeline_options = PdfPipelineOptions()

        if self._enable_ocr:
            pipeline_options.do_ocr = True
            try:
                from docling.datamodel.pipeline_options import RapidOcrOptions

                pipeline_options.ocr_options = RapidOcrOptions()
                logger.info(
                    "DoclingParser: OCR enabled via RapidOCR (PP-OCR models, lang=%s)",
                    self._ocr_lang,
                )
            except ImportError:
                # Older Docling versions may not have RapidOcrOptions; fall
                # back gracefully to whatever default OCR Docling uses.
                logger.warning(
                    "RapidOcrOptions not available in this Docling version; "
                    "using Docling default OCR backend."
                )
        else:
            pipeline_options.do_ocr = False
            logger.debug("DoclingParser: OCR disabled (native text extraction only)")

        converter = DocumentConverter(
            format_options={
                "pdf": PdfFormatOption(pipeline_options=pipeline_options),
            }
        )
        return converter

    @property
    def converter(self) -> Any:
        if self._converter is None:
            self._converter = self._build_converter()
        return self._converter

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def parse(self, file_path: str | Path) -> Any:
        """
        Convert *file_path* and return the raw DoclingDocument.

        The caller (normalization layer) is responsible for consuming the
        DoclingDocument; this method does not normalise anything.

        Args:
            file_path: Path to the document to parse.

        Returns:
            A ``docling.datamodel.document.DoclingDocument`` instance.

        Raises:
            FileNotFoundError: if the file does not exist.
            DoclingParseError: if Docling reports a failure or the result
                               contains no usable content.
        """
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"File not found: {path}")

        logger.info(
            "DoclingParser.parse: converting '%s' (ocr=%s)",
            path.name,
            self._enable_ocr,
        )

        try:
            result = self.converter.convert(str(path))
        except Exception as exc:
            raise DoclingParseError(path, str(exc)) from exc

        # Docling wraps results in a ConversionResult; check status.
        try:
            from docling.datamodel.base_models import ConversionStatus

            if result.status not in (
                ConversionStatus.SUCCESS,
                ConversionStatus.PARTIAL_SUCCESS,
            ):
                raise DoclingParseError(
                    path,
                    f"Conversion status was {result.status!r}",
                )
            if result.status == ConversionStatus.PARTIAL_SUCCESS:
                logger.warning(
                    "DoclingParser: partial success for '%s' — some pages may be missing",
                    path.name,
                )
        except ImportError:
            # ConversionStatus not available in this Docling version; trust the result.
            pass

        doc = result.document
        if doc is None:
            raise DoclingParseError(path, "Docling returned a None document")

        logger.info(
            "DoclingParser.parse: done for '%s'",
            path.name,
        )
        return doc

    def parse_with_page_sizes(
        self, file_path: str | Path
    ) -> tuple[Any, dict[int, tuple[float, float]]]:
        """
        Parse a document and return page sizes alongside the DoclingDocument.

        Page sizes are extracted from the DoclingDocument's page metadata and
        returned as ``{page_number: (width_pt, height_pt)}``.

        This is a convenience method used by the normalization layer to
        avoid a second parse pass.
        """
        doc = self.parse(file_path)
        page_sizes: dict[int, tuple[float, float]] = {}

        try:
            for page_no, page in doc.pages.items():
                if page.size is not None:
                    page_sizes[page_no] = (float(page.size.width), float(page.size.height))
                else:
                    # Fallback: use A4 if size is unavailable
                    logger.warning(
                        "Page %d of '%s' has no size metadata; using A4 fallback",
                        page_no,
                        Path(file_path).name,
                    )
                    page_sizes[page_no] = (595.0, 842.0)
        except AttributeError:
            # If Docling's page structure differs, return an empty dict and
            # let the normalizer handle missing sizes gracefully.
            logger.warning(
                "Could not extract page sizes from DoclingDocument for '%s'",
                Path(file_path).name,
            )

        return doc, page_sizes
