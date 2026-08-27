"""
Docling → common schema normalizer.

Converts a ``DoclingDocument`` into a flat list of ``DocumentElement``
objects using our internal Pydantic schema.

Key responsibilities:
  - Map Docling element types (TextItem, TableItem, PictureItem, etc.)
    to our ElementType enum.
  - Convert Docling bounding boxes (document-space, bottom-left origin,
    units in points) to normalised [0.0–1.0] top-left-origin coordinates.
  - Attach page metadata.
  - Leave confidence as None (native extraction, no OCR confidence).
  - Tag all elements as SourceProcessor.DOCLING.

Nothing in this module imports from anywhere outside doc_read/schemas
and doc_read/normalization.  Docling types are accessed via duck-typing
so this module does not need to import docling directly.
"""

from __future__ import annotations

import logging
from typing import Any

from doc_read.schemas.document import (
    BoundingBox,
    DocumentElement,
    ElementType,
    PageMetadata,
    SourceProcessor,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Docling label → ElementType mapping
# ---------------------------------------------------------------------------

# Docling uses DocItemLabel (an enum) to classify content.
# We map common labels to our ElementType; everything else → UNKNOWN.
_LABEL_MAP: dict[str, ElementType] = {
    # Text-like
    "text": ElementType.TEXT,
    "paragraph": ElementType.TEXT,
    "body_text": ElementType.TEXT,
    # Headings / titles
    "title": ElementType.TITLE,
    "section_header": ElementType.TITLE,
    "page_header": ElementType.TITLE,
    "page_footer": ElementType.TEXT,
    # Lists
    "list_item": ElementType.LIST_ITEM,
    # Tables
    "table": ElementType.TABLE,
    # Figures / images
    "picture": ElementType.IMAGE,
    "figure": ElementType.IMAGE,
    # Captions
    "caption": ElementType.CAPTION,
    "footnote": ElementType.TEXT,
    # Fallback
    "formula": ElementType.TEXT,
    "code": ElementType.TEXT,
}


def _map_label(label: Any) -> ElementType:
    """Convert a Docling DocItemLabel to our ElementType."""
    if label is None:
        return ElementType.UNKNOWN
    # DocItemLabel is an Enum; .value gives the string key.
    label_str = label.value if hasattr(label, "value") else str(label)
    return _LABEL_MAP.get(label_str.lower(), ElementType.UNKNOWN)


# ---------------------------------------------------------------------------
# Bounding box conversion
# ---------------------------------------------------------------------------


def _normalize_docling_bbox(
    bbox: Any,
    page_width: float,
    page_height: float,
) -> BoundingBox | None:
    """
    Convert a Docling BoundingBox to our normalised representation.

    Docling coordinate system:
      - Origin: bottom-left of the page.
      - Units: points.
      - Attributes: l (left), t (top from bottom), r (right), b (bottom from bottom).
        Note: In Docling's bottom-left system, t > b (t is closer to the top of page).

    Our coordinate system:
      - Origin: top-left of the page.
      - Units: normalised [0.0, 1.0] relative to page dimensions.

    Conversion:
      x0 = bbox.l / page_width
      y0 = 1.0 - (bbox.t / page_height)   ← flip vertical axis
      x1 = bbox.r / page_width
      y1 = 1.0 - (bbox.b / page_height)
    """
    if bbox is None:
        return None

    if page_width <= 0 or page_height <= 0:
        logger.warning("Invalid page dimensions (%s x %s); skipping bbox", page_width, page_height)
        return None

    try:
        l = float(bbox.l)
        t = float(bbox.t)
        r = float(bbox.r)
        b = float(bbox.b)
    except (AttributeError, TypeError, ValueError) as exc:
        logger.debug("Cannot read Docling bbox attributes: %s", exc)
        return None

    # Clamp to valid range before normalising
    x0 = max(0.0, min(1.0, l / page_width))
    x1 = max(0.0, min(1.0, r / page_width))
    # Flip Y: Docling t/b are from bottom; convert to top-left origin
    y0 = max(0.0, min(1.0, 1.0 - t / page_height))
    y1 = max(0.0, min(1.0, 1.0 - b / page_height))

    # Ensure ordering (flipping might swap y0/y1)
    if y0 > y1:
        y0, y1 = y1, y0
    if x0 > x1:
        x0, x1 = x1, x0

    try:
        return BoundingBox(x0=x0, y0=y0, x1=x1, y1=y1)
    except ValueError as exc:
        logger.debug("BoundingBox validation failed: %s", exc)
        return None


# ---------------------------------------------------------------------------
# Main normalizer
# ---------------------------------------------------------------------------


def normalize_docling_result(
    docling_doc: Any,
    page_sizes: dict[int, tuple[float, float]],
    ocr_applied: bool = False,
) -> tuple[list[DocumentElement], list[PageMetadata]]:
    """
    Convert a DoclingDocument into lists of DocumentElement and PageMetadata.

    Args:
        docling_doc:  A ``DoclingDocument`` instance (duck-typed).
        page_sizes:   Mapping of {page_number: (width_pt, height_pt)}.
                      1-based page numbers as returned by DoclingParser.
        ocr_applied:  True if Docling's OCR was enabled for this document.

    Returns:
        (elements, pages) tuple.
    """
    elements: list[DocumentElement] = []
    page_element_counts: dict[int, int] = {}

    # Determine the processor tag
    processor = SourceProcessor.RAPIDOCR if ocr_applied else SourceProcessor.DOCLING

    # Collect all item iterables that Docling exposes
    # (texts, tables, pictures are the primary collections)
    item_collections: list[Any] = []
    for attr in ("texts", "tables", "pictures", "key_value_items"):
        collection = getattr(docling_doc, attr, None)
        if collection:
            item_collections.append(collection)

    for collection in item_collections:
        for item in collection:
            # Each item has .prov (list of ProvenanceItem) with .page_no and .bbox
            prov_list = getattr(item, "prov", None) or []
            if not prov_list:
                # No provenance — create an element without position
                _add_element(
                    elements,
                    page_element_counts,
                    item=item,
                    page_no=1,
                    bbox=None,
                    processor=processor,
                )
                continue

            # Use the first provenance entry (items can span multiple pages
            # in theory, but we take the primary location)
            prov = prov_list[0]
            page_no = int(getattr(prov, "page_no", 1))
            width_pt, height_pt = page_sizes.get(page_no, (595.0, 842.0))

            raw_bbox = getattr(prov, "bbox", None)
            bbox = _normalize_docling_bbox(raw_bbox, width_pt, height_pt)

            _add_element(
                elements,
                page_element_counts,
                item=item,
                page_no=page_no,
                bbox=bbox,
                processor=processor,
            )

    # Build PageMetadata for every page that appears in page_sizes
    pages: list[PageMetadata] = []
    for page_no, (width_pt, height_pt) in sorted(page_sizes.items()):
        pages.append(
            PageMetadata(
                page_number=page_no,
                width_pt=width_pt,
                height_pt=height_pt,
                element_count=page_element_counts.get(page_no, 0),
                ocr_applied=ocr_applied,
            )
        )

    logger.info(
        "docling_normalizer: %d elements across %d pages (ocr=%s)",
        len(elements),
        len(pages),
        ocr_applied,
    )
    return elements, pages


def _add_element(
    elements: list[DocumentElement],
    page_counts: dict[int, int],
    item: Any,
    page_no: int,
    bbox: BoundingBox | None,
    processor: SourceProcessor,
) -> None:
    """Create a DocumentElement from a Docling item and append it."""
    # Extract text content
    content = ""
    if hasattr(item, "text") and item.text:
        content = item.text
    elif hasattr(item, "export_to_markdown"):
        try:
            content = item.export_to_markdown()
        except Exception:
            content = ""
    elif hasattr(item, "caption_text"):
        content = item.caption_text or ""

    if not content:
        # Skip elements with no content
        return

    label = getattr(item, "label", None)
    element_type = _map_label(label)

    elements.append(
        DocumentElement(
            page_number=page_no,
            element_type=element_type,
            content=content,
            bbox=bbox,
            confidence=None,  # Native extraction — no OCR confidence
            source_processor=processor,
        )
    )
    page_counts[page_no] = page_counts.get(page_no, 0) + 1
