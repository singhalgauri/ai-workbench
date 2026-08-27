"""OCR sub-package: configuration, scan detection, rasterization, PaddleOCR wrapper."""

from .ocr_config import OcrBackend, OcrConfig
from .scan_detector import is_page_scanned, is_document_scanned
from .rasterizer import rasterize_pdf_page, RasterizationError
from .paddle_ocr import PaddleOcrWrapper, RawOcrLine, OcrProcessingError

__all__ = [
    "OcrBackend",
    "OcrConfig",
    "is_page_scanned",
    "is_document_scanned",
    "rasterize_pdf_page",
    "RasterizationError",
    "PaddleOcrWrapper",
    "RawOcrLine",
    "OcrProcessingError",
]
