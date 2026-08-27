"""
PDF page rasterizer.

Converts a single PDF page into a PIL Image using PyMuPDF (pymupdf).
This is only used on the standalone-PaddleOCR path, where we need to
supply page images directly to the OCR engine.

On the Docling+RapidOCR path, Docling handles rasterization internally
and this module is not called.

All PyMuPDF imports are isolated here.
"""

from __future__ import annotations

import logging
from pathlib import Path

from PIL import Image

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------


class RasterizationError(RuntimeError):
    """Raised when a PDF page cannot be rendered to an image."""

    def __init__(self, path: str | Path, page_index: int, reason: str) -> None:
        self.path = Path(path)
        self.page_index = page_index
        self.reason = reason
        super().__init__(
            f"Failed to rasterize page {page_index} of '{self.path.name}': {reason}"
        )


# ---------------------------------------------------------------------------
# Rasterization
# ---------------------------------------------------------------------------


def rasterize_pdf_page(
    pdf_path: str | Path,
    page_index: int,
    dpi: int = 200,
) -> Image.Image:
    """
    Render a single PDF page to a PIL Image.

    Args:
        pdf_path:    Path to the PDF file.
        page_index:  0-based page index to render.
        dpi:         Output resolution.  200 DPI is a reasonable default
                     for PaddleOCR; use 300 for higher accuracy.

    Returns:
        A PIL Image (RGB mode) of the rendered page.

    Raises:
        FileNotFoundError:   if *pdf_path* does not exist.
        RasterizationError:  if PyMuPDF cannot open or render the page.
    """
    path = Path(pdf_path)
    if not path.exists():
        raise FileNotFoundError(f"PDF not found: {path}")

    try:
        import pymupdf  # type: ignore[import]
    except ImportError as exc:
        raise RasterizationError(
            path, page_index, "pymupdf is not installed. Run: pip install pymupdf"
        ) from exc

    try:
        doc = pymupdf.open(str(path))
    except Exception as exc:
        raise RasterizationError(path, page_index, f"Cannot open PDF: {exc}") from exc

    try:
        if page_index < 0 or page_index >= len(doc):
            raise RasterizationError(
                path,
                page_index,
                f"Page index {page_index} out of range (document has {len(doc)} pages)",
            )

        page = doc.load_page(page_index)
        zoom = dpi / 72.0  # 72 pt/inch is PyMuPDF's default resolution
        matrix = pymupdf.Matrix(zoom, zoom)
        pix = page.get_pixmap(matrix=matrix, colorspace=pymupdf.csRGB)

        # Convert pixmap bytes → PIL Image in memory (no temp file needed)
        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        logger.debug(
            "Rasterized page %d of '%s' at %d DPI → %dx%d px",
            page_index,
            path.name,
            dpi,
            pix.width,
            pix.height,
        )
        return img

    except RasterizationError:
        raise
    except Exception as exc:
        raise RasterizationError(path, page_index, str(exc)) from exc
    finally:
        doc.close()


def get_pdf_page_count(pdf_path: str | Path) -> int:
    """
    Return the number of pages in a PDF without rasterizing anything.

    Raises:
        FileNotFoundError: if the file does not exist.
        RasterizationError: if the file cannot be opened as a PDF.
    """
    path = Path(pdf_path)
    if not path.exists():
        raise FileNotFoundError(f"PDF not found: {path}")

    try:
        import pymupdf  # type: ignore[import]

        doc = pymupdf.open(str(path))
        count = len(doc)
        doc.close()
        return count
    except ImportError as exc:
        raise RasterizationError(path, 0, "pymupdf is not installed") from exc
    except Exception as exc:
        raise RasterizationError(path, 0, f"Cannot open PDF: {exc}") from exc


def get_pdf_page_text(pdf_path: str | Path, page_index: int) -> str:
    """
    Extract raw text from a single PDF page using PyMuPDF.

    Used by the scan detector to sample page text before deciding
    whether to engage the OCR path.  This is a lightweight operation
    that does not require rasterization.

    Returns an empty string if the page has no extractable text.
    """
    path = Path(pdf_path)
    if not path.exists():
        raise FileNotFoundError(f"PDF not found: {path}")

    try:
        import pymupdf  # type: ignore[import]

        doc = pymupdf.open(str(path))
        try:
            if page_index < 0 or page_index >= len(doc):
                return ""
            page = doc.load_page(page_index)
            return page.get_text("text")
        finally:
            doc.close()
    except ImportError:
        logger.warning("pymupdf not available; cannot sample page text")
        return ""
    except Exception as exc:
        logger.warning("Failed to extract text from page %d: %s", page_index, exc)
        return ""
