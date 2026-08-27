"""
PaddleOCR → common schema normalizer.

Converts a list of RawOcrLine objects (from PaddleOcrWrapper) into
DocumentElement objects using our common Pydantic schema.

Key responsibilities:
  - Convert PaddleOCR's 4-point polygon bounding box (pixel space) to
    an axis-aligned bounding box, then normalise to [0.0–1.0].
  - Preserve confidence scores.
  - Tag elements as SourceProcessor.PADDLEOCR.

PaddleOCR coordinate system:
  - Origin: top-left of the image.
  - Units: pixels.
  - Bbox: 4 corner points [[x1,y1],[x2,y2],[x3,y3],[x4,y4]] ordered
    top-left → top-right → bottom-right → bottom-left (may vary with
    rotation; we use min/max to produce axis-aligned bounds).

Our coordinate system:
  - Origin: top-left of the page.
  - Units: normalised [0.0, 1.0] relative to page dimensions.
"""

from __future__ import annotations

import logging

from doc_read.ocr.paddle_ocr import RawOcrLine
from doc_read.schemas.document import (
    BoundingBox,
    DocumentElement,
    ElementType,
    PageMetadata,
    SourceProcessor,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Bbox conversion
# ---------------------------------------------------------------------------


def _polygon_to_axis_aligned_bbox(
    points: list[list[float]],
    image_width: float,
    image_height: float,
) -> BoundingBox | None:
    """
    Convert a 4-point polygon to an axis-aligned normalised BoundingBox.

    Args:
        points:        4 corners in pixel space [[x,y], ...].
        image_width:   Width of the source image in pixels.
        image_height:  Height of the source image in pixels.

    Returns:
        A normalised BoundingBox, or None if conversion fails.
    """
    if image_width <= 0 or image_height <= 0:
        logger.warning(
            "Invalid image dimensions (%s x %s); cannot normalise bbox",
            image_width,
            image_height,
        )
        return None

    try:
        xs = [float(p[0]) for p in points]
        ys = [float(p[1]) for p in points]
    except (IndexError, TypeError, ValueError) as exc:
        logger.debug("Cannot parse bbox points %s: %s", points, exc)
        return None

    x0 = max(0.0, min(xs)) / image_width
    y0 = max(0.0, min(ys)) / image_height
    x1 = min(1.0, max(xs) / image_width)
    y1 = min(1.0, max(ys) / image_height)

    # Clamp to [0, 1] strictly
    x0 = max(0.0, min(1.0, x0))
    y0 = max(0.0, min(1.0, y0))
    x1 = max(0.0, min(1.0, x1))
    y1 = max(0.0, min(1.0, y1))

    if x0 > x1:
        x0, x1 = x1, x0
    if y0 > y1:
        y0, y1 = y1, y0

    try:
        return BoundingBox(x0=x0, y0=y0, x1=x1, y1=y1)
    except ValueError as exc:
        logger.debug("BoundingBox validation error: %s", exc)
        return None


# ---------------------------------------------------------------------------
# Main normalizer
# ---------------------------------------------------------------------------


def normalize_paddle_results(
    raw_lines: list[RawOcrLine],
    image_width: float,
    image_height: float,
    page_number: int,
) -> tuple[list[DocumentElement], PageMetadata]:
    """
    Convert PaddleOCR raw lines into DocumentElements and PageMetadata.

    All elements are tagged with ElementType.TEXT since PaddleOCR does not
    distinguish structural types (title, list item, etc.).

    Args:
        raw_lines:     Output of PaddleOcrWrapper.run_ocr().
        image_width:   Width of the source image in pixels.
        image_height:  Height of the source image in pixels.
        page_number:   1-based page number this image came from.

    Returns:
        (elements, page_metadata) tuple.
    """
    elements: list[DocumentElement] = []

    for line in raw_lines:
        if not line.text.strip():
            continue  # Skip blank detections

        bbox = _polygon_to_axis_aligned_bbox(
            line.bbox_points,
            image_width,
            image_height,
        )

        elements.append(
            DocumentElement(
                page_number=page_number,
                element_type=ElementType.TEXT,
                content=line.text,
                bbox=bbox,
                confidence=line.confidence,
                source_processor=SourceProcessor.PADDLEOCR,
            )
        )

    page_meta = PageMetadata(
        page_number=page_number,
        width_pt=image_width,
        height_pt=image_height,
        element_count=len(elements),
        ocr_applied=True,
    )

    logger.info(
        "paddle_normalizer: page %d → %d elements (image %dx%d px)",
        page_number,
        len(elements),
        int(image_width),
        int(image_height),
    )
    return elements, page_meta
