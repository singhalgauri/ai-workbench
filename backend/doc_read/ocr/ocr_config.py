"""
OCR engine configuration.

OcrConfig controls which OCR backend the pipeline uses and
any engine-specific parameters.  Keeping it here means the
pipeline and router only depend on this small config object,
not on engine-specific imports.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class OcrBackend(str, Enum):
    """
    Selects the OCR processing path.

    DOCLING_RAPIDOCR
        Use Docling's built-in RapidOCR (PP-OCR) path.
        Docling handles rasterization internally.
        This is the primary, recommended path.

    STANDALONE_PADDLE
        Use PaddleOCR directly on rasterized page images produced by
        PyMuPDF.  Use when Docling cannot handle the input format or
        when the standalone path is preferred for testing.
    """

    DOCLING_RAPIDOCR = "docling_rapidocr"
    STANDALONE_PADDLE = "standalone_paddle"


@dataclass
class OcrConfig:
    """
    Configuration passed to the pipeline to control OCR behaviour.

    Fields:
        backend:             Which OCR engine to use.
        lang:                Language code (e.g. 'en', 'ch', 'fr').
        use_gpu:             Enable GPU inference where supported.
        scanned_threshold:   Minimum printable-character count per page
                             below which a page is considered scanned.
        raster_dpi:          DPI used when rasterizing PDF pages for the
                             standalone OCR path.
    """

    backend: OcrBackend = OcrBackend.DOCLING_RAPIDOCR
    lang: str = "en"
    use_gpu: bool = False
    scanned_threshold: int = 50
    raster_dpi: int = 200
