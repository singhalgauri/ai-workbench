"""
Tests for normalization/docling_normalizer.py and normalization/paddle_normalizer.py

Covers:
  - BoundingBox conversion (Docling bottom-left → top-left normalised)
  - PaddleOCR polygon → axis-aligned normalised bbox
  - Element type mapping
  - Empty input handling
  - Confidence preservation
"""

import pytest
from unittest.mock import MagicMock

from doc_read.normalization.docling_normalizer import (
    normalize_docling_result,
    _normalize_docling_bbox,
    _map_label,
)
from doc_read.normalization.paddle_normalizer import (
    normalize_paddle_results,
    _polygon_to_axis_aligned_bbox,
)
from doc_read.ocr.paddle_ocr import RawOcrLine
from doc_read.schemas.document import ElementType, SourceProcessor


# ---------------------------------------------------------------------------
# Docling bbox conversion
# ---------------------------------------------------------------------------


class TestNormalizeDoclingBbox:
    def _make_bbox(self, l, t, r, b):
        m = MagicMock()
        m.l, m.t, m.r, m.b = l, t, r, b
        return m

    def test_full_page_bbox(self):
        # Page is 612 x 792 pt.  A bbox covering the full page.
        bbox = self._make_bbox(l=0, t=792, r=612, b=0)
        result = _normalize_docling_bbox(bbox, 612.0, 792.0)
        assert result is not None
        assert result.x0 == pytest.approx(0.0)
        assert result.y0 == pytest.approx(0.0)
        assert result.x1 == pytest.approx(1.0)
        assert result.y1 == pytest.approx(1.0)

    def test_top_quarter_of_page(self):
        # Top quarter: l=0, t=792, r=612, b=594 in Docling coords
        # → x0=0, y0=0, x1=1, y1=0.25 in our system
        bbox = self._make_bbox(l=0, t=792, r=612, b=594)
        result = _normalize_docling_bbox(bbox, 612.0, 792.0)
        assert result is not None
        assert result.y0 == pytest.approx(0.0)
        assert result.y1 == pytest.approx(0.25)

    def test_none_bbox_returns_none(self):
        assert _normalize_docling_bbox(None, 612.0, 792.0) is None

    def test_zero_page_dimensions_returns_none(self):
        bbox = self._make_bbox(l=0, t=100, r=100, b=0)
        assert _normalize_docling_bbox(bbox, 0.0, 792.0) is None

    def test_clamping_oversized_coords(self):
        # Coords slightly outside page — should be clamped to [0, 1]
        bbox = self._make_bbox(l=-10, t=800, r=620, b=-5)
        result = _normalize_docling_bbox(bbox, 612.0, 792.0)
        assert result is not None
        assert result.x0 == pytest.approx(0.0)
        assert result.x1 == pytest.approx(1.0)


# ---------------------------------------------------------------------------
# Docling label mapping
# ---------------------------------------------------------------------------


class TestMapLabel:
    def test_text_label(self):
        label = MagicMock(value="text")
        assert _map_label(label) == ElementType.TEXT

    def test_title_label(self):
        label = MagicMock(value="title")
        assert _map_label(label) == ElementType.TITLE

    def test_table_label(self):
        label = MagicMock(value="table")
        assert _map_label(label) == ElementType.TABLE

    def test_unknown_label(self):
        label = MagicMock(value="something_new")
        assert _map_label(label) == ElementType.UNKNOWN

    def test_none_label(self):
        assert _map_label(None) == ElementType.UNKNOWN


# ---------------------------------------------------------------------------
# normalize_docling_result
# ---------------------------------------------------------------------------


class TestNormalizeDoclingResult:
    def _make_docling_doc(self, items=None):
        mock_doc = MagicMock()
        mock_doc.tables = []
        mock_doc.pictures = []
        mock_doc.key_value_items = []
        if items is None:
            mock_doc.texts = []
        else:
            mock_doc.texts = items
        return mock_doc

    def _make_item(self, text, page_no=1, label_val="text"):
        item = MagicMock()
        item.text = text
        item.label = MagicMock(value=label_val)
        bbox = MagicMock(l=72, t=720, r=300, b=700)
        item.prov = [MagicMock(page_no=page_no, bbox=bbox)]
        return item

    def test_empty_document(self):
        doc = self._make_docling_doc()
        elements, pages = normalize_docling_result(doc, {1: (612.0, 792.0)})
        assert elements == []
        assert len(pages) == 1

    def test_single_text_item(self):
        item = self._make_item("Hello World")
        doc = self._make_docling_doc(items=[item])
        elements, pages = normalize_docling_result(doc, {1: (612.0, 792.0)})
        assert len(elements) == 1
        assert elements[0].content == "Hello World"
        assert elements[0].source_processor == SourceProcessor.DOCLING
        assert elements[0].confidence is None

    def test_ocr_applied_tags_rapidocr(self):
        item = self._make_item("OCR text")
        doc = self._make_docling_doc(items=[item])
        elements, _ = normalize_docling_result(doc, {1: (612.0, 792.0)}, ocr_applied=True)
        assert elements[0].source_processor == SourceProcessor.RAPIDOCR

    def test_page_metadata_element_count(self):
        items = [self._make_item(f"Item {i}") for i in range(3)]
        doc = self._make_docling_doc(items=items)
        _, pages = normalize_docling_result(doc, {1: (612.0, 792.0)})
        assert pages[0].element_count == 3

    def test_item_without_content_is_skipped(self):
        item = MagicMock()
        item.text = ""
        item.label = MagicMock(value="text")
        item.prov = [MagicMock(page_no=1, bbox=MagicMock(l=0, t=100, r=100, b=0))]
        # export_to_markdown also returns empty
        item.export_to_markdown.return_value = ""
        item.caption_text = ""
        doc = self._make_docling_doc(items=[item])
        elements, _ = normalize_docling_result(doc, {1: (612.0, 792.0)})
        assert elements == []


# ---------------------------------------------------------------------------
# PaddleOCR polygon → axis-aligned bbox
# ---------------------------------------------------------------------------


class TestPolygonToAxisAlignedBbox:
    def test_axis_aligned_box(self):
        # Perfect rectangle: [[10,5],[90,5],[90,45],[10,45]]
        points = [[10, 5], [90, 5], [90, 45], [10, 45]]
        result = _polygon_to_axis_aligned_bbox(points, 100.0, 50.0)
        assert result is not None
        assert result.x0 == pytest.approx(0.1)
        assert result.y0 == pytest.approx(0.1)
        assert result.x1 == pytest.approx(0.9)
        assert result.y1 == pytest.approx(0.9)

    def test_full_image_bbox(self):
        points = [[0, 0], [100, 0], [100, 50], [0, 50]]
        result = _polygon_to_axis_aligned_bbox(points, 100.0, 50.0)
        assert result.x0 == pytest.approx(0.0)
        assert result.y1 == pytest.approx(1.0)

    def test_zero_image_dimensions_returns_none(self):
        points = [[0, 0], [10, 0], [10, 10], [0, 10]]
        assert _polygon_to_axis_aligned_bbox(points, 0.0, 100.0) is None

    def test_out_of_bounds_coords_are_clamped(self):
        # PaddleOCR can occasionally return coords slightly outside image
        points = [[-5, -5], [105, -5], [105, 55], [-5, 55]]
        result = _polygon_to_axis_aligned_bbox(points, 100.0, 50.0)
        assert result.x0 == pytest.approx(0.0)
        assert result.y0 == pytest.approx(0.0)
        assert result.x1 == pytest.approx(1.0)
        assert result.y1 == pytest.approx(1.0)


# ---------------------------------------------------------------------------
# normalize_paddle_results
# ---------------------------------------------------------------------------


class TestNormalizePaddleResults:
    def _make_line(self, text, conf=0.95):
        return RawOcrLine(
            bbox_points=[[10, 5], [80, 5], [80, 20], [10, 20]],
            text=text,
            confidence=conf,
        )

    def test_empty_input(self):
        elements, page_meta = normalize_paddle_results([], 100.0, 50.0, page_number=1)
        assert elements == []
        assert page_meta.element_count == 0
        assert page_meta.ocr_applied is True

    def test_single_line(self):
        lines = [self._make_line("Invoice Total", 0.97)]
        elements, page_meta = normalize_paddle_results(lines, 100.0, 50.0, page_number=2)
        assert len(elements) == 1
        assert elements[0].content == "Invoice Total"
        assert elements[0].confidence == pytest.approx(0.97)
        assert elements[0].source_processor == SourceProcessor.PADDLEOCR
        assert elements[0].page_number == 2
        assert page_meta.element_count == 1

    def test_blank_line_is_skipped(self):
        lines = [self._make_line("   ")]
        elements, _ = normalize_paddle_results(lines, 100.0, 50.0, page_number=1)
        assert elements == []

    def test_bbox_is_normalized(self):
        lines = [self._make_line("text")]
        elements, _ = normalize_paddle_results(lines, 100.0, 50.0, page_number=1)
        bb = elements[0].bbox
        assert bb is not None
        assert 0.0 <= bb.x0 <= 1.0
        assert 0.0 <= bb.y1 <= 1.0
