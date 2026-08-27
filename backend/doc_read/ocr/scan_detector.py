"""
Scanned-page / OCR-needed detection.

Uses a simple, deterministic text-density heuristic:
  - Count printable (non-whitespace) characters in the extracted text.
  - If the count is below *threshold*, treat the page as scanned.

This approach is intentionally minimal so it can be replaced by a
more sophisticated classifier (e.g. pixel-variance, font-count) without
touching the rest of the pipeline.

All detection logic lives here, isolated from the pipeline and router.
"""

from __future__ import annotations

import logging
import string

logger = logging.getLogger(__name__)

# Characters that indicate genuine extractable text.
_PRINTABLE = set(string.printable) - set(string.whitespace)


def _printable_char_count(text: str) -> int:
    """Return the number of printable, non-whitespace characters in *text*."""
    return sum(1 for ch in text if ch in _PRINTABLE)


def is_page_scanned(page_text: str, threshold: int = 50) -> bool:
    """
    Return True if *page_text* suggests the page is a scanned image.

    A page is considered scanned when the number of printable characters
    is strictly below *threshold*.

    Args:
        page_text:  Raw text extracted from the page by the PDF parser.
        threshold:  Minimum printable-character count for native text.
                    Default 50 is a conservative value that avoids false
                    positives on pages with a single short paragraph.

    Returns:
        True  → page should be processed with OCR.
        False → page has sufficient extractable text.
    """
    count = _printable_char_count(page_text)
    result = count < threshold
    logger.debug(
        "scan_detector: %d printable chars, threshold=%d → scanned=%s",
        count,
        threshold,
        result,
    )
    return result


def is_document_scanned(
    page_texts: list[str],
    threshold: int = 50,
    scanned_page_ratio: float = 0.5,
) -> bool:
    """
    Return True if *enough* pages in the document appear to be scanned.

    A document is treated as 'scanned' when the fraction of scanned pages
    exceeds *scanned_page_ratio*.  This is useful for routing the whole
    document to an OCR-aware parser rather than deciding per-page.

    Args:
        page_texts:          List of per-page text strings.
        threshold:           Passed to is_page_scanned.
        scanned_page_ratio:  Fraction of pages that must appear scanned
                             to return True.  Default 0.5.

    Returns:
        True  → treat document as scanned; use OCR-enabled path.
        False → treat document as native; use standard Docling path.
    """
    if not page_texts:
        # Empty document — caller handles this case
        return False

    scanned_count = sum(
        1 for t in page_texts if is_page_scanned(t, threshold)
    )
    ratio = scanned_count / len(page_texts)
    result = ratio >= scanned_page_ratio

    logger.info(
        "scan_detector: %d/%d pages scanned (%.0f%%), document scanned=%s",
        scanned_count,
        len(page_texts),
        ratio * 100,
        result,
    )
    return result
