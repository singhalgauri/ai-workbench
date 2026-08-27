"""
Tests for schemas/document.py

Covers:
  - BoundingBox validation (valid, invalid ordering, out-of-range)
  - DocumentElement construction
  - PageMetadata construction
  - DocumentReadResult factory and properties
  - ProcessingError
"""

import pytest
from pydantic import ValidationError

from doc_read.schemas.document import (
    BoundingBox,
    DocumentElement,
    DocumentReadResult,
    DocumentType,
    ElementType,
    PageMetadata,
    ProcessingError,
    SourceProcessor,
)


# ---------------------------------------------------------------------------
# BoundingBox
# ---------------------------------------------------------------------------


class TestBoundingBox:
    def test_valid_bbox(self):
        bb = BoundingBox(x0=0.1, y0=0.2, x1=0.8, y1=0.9)
        assert bb.x0 == pytest.approx(0.1)
        assert bb.width == pytest.approx(0.7)
        assert bb.height == pytest.approx(0.7)

    def test_zero_area_bbox_is_valid(self):
        """A point bbox (x0==x1, y0==y1) is technically valid."""
        bb = BoundingBox(x0=0.5, y0=0.5, x1=0.5, y1=0.5)
        assert bb.area == pytest.approx(0.0)

    def test_full_page_bbox(self):
        bb = BoundingBox(x0=0.0, y0=0.0, x1=1.0, y1=1.0)
        assert bb.area == pytest.approx(1.0)

    def test_x0_greater_than_x1_raises(self):
        with pytest.raises(ValidationError, match="x0"):
            BoundingBox(x0=0.9, y0=0.0, x1=0.1, y1=1.0)

    def test_y0_greater_than_y1_raises(self):
        with pytest.raises(ValidationError, match="y0"):
            BoundingBox(x0=0.0, y0=0.8, x1=1.0, y1=0.2)

    def test_out_of_range_raises(self):
        with pytest.raises(ValidationError):
            BoundingBox(x0=-0.1, y0=0.0, x1=1.0, y1=1.0)

    def test_value_above_1_raises(self):
        with pytest.raises(ValidationError):
            BoundingBox(x0=0.0, y0=0.0, x1=1.5, y1=1.0)


# ---------------------------------------------------------------------------
# DocumentElement
# ---------------------------------------------------------------------------


class TestDocumentElement:
    def test_minimal_element(self):
        el = DocumentElement(
            page_number=1,
            content="Test text",
            source_processor=SourceProcessor.DOCLING,
        )
        assert el.page_number == 1
        assert el.content == "Test text"
        assert el.confidence is None
        assert el.bbox is None
        assert el.element_type == ElementType.UNKNOWN

    def test_element_with_bbox_and_confidence(self):
        bb = BoundingBox(x0=0.1, y0=0.1, x1=0.9, y1=0.2)
        el = DocumentElement(
            page_number=2,
            element_type=ElementType.TITLE,
            content="Chapter 1",
            bbox=bb,
            confidence=0.97,
            source_processor=SourceProcessor.PADDLEOCR,
        )
        assert el.confidence == pytest.approx(0.97)
        assert el.bbox.x0 == pytest.approx(0.1)

    def test_page_number_must_be_positive(self):
        with pytest.raises(ValidationError):
            DocumentElement(
                page_number=0,
                content="x",
                source_processor=SourceProcessor.DOCLING,
            )

    def test_confidence_out_of_range_raises(self):
        with pytest.raises(ValidationError):
            DocumentElement(
                page_number=1,
                content="x",
                confidence=1.5,
                source_processor=SourceProcessor.PADDLEOCR,
            )

    def test_element_id_is_generated(self):
        el1 = DocumentElement(
            page_number=1, content="a", source_processor=SourceProcessor.DOCLING
        )
        el2 = DocumentElement(
            page_number=1, content="a", source_processor=SourceProcessor.DOCLING
        )
        assert el1.element_id != el2.element_id


# ---------------------------------------------------------------------------
# PageMetadata
# ---------------------------------------------------------------------------


class TestPageMetadata:
    def test_valid_page(self):
        pm = PageMetadata(page_number=1, width_pt=612.0, height_pt=792.0)
        assert pm.ocr_applied is False
        assert pm.element_count == 0

    def test_page_number_must_be_positive(self):
        with pytest.raises(ValidationError):
            PageMetadata(page_number=0, width_pt=100.0, height_pt=100.0)

    def test_dimensions_must_be_positive(self):
        with pytest.raises(ValidationError):
            PageMetadata(page_number=1, width_pt=0.0, height_pt=100.0)


# ---------------------------------------------------------------------------
# DocumentReadResult
# ---------------------------------------------------------------------------


class TestDocumentReadResult:
    def _make_result(self, **kwargs):
        defaults = dict(
            filename="test.pdf",
            document_type=DocumentType.PDF,
            source_processor=SourceProcessor.DOCLING,
        )
        defaults.update(kwargs)
        return DocumentReadResult(**defaults)

    def test_defaults(self):
        r = self._make_result()
        assert r.success is True
        assert r.total_elements == 0
        assert r.page_count == 0
        assert r.has_errors is False

    def test_make_failure(self):
        r = DocumentReadResult.make_failure(
            filename="bad.xyz",
            document_type=DocumentType.UNSUPPORTED,
            error_type="unsupported_file_type",
            message="Not supported",
        )
        assert r.success is False
        assert len(r.errors) == 1
        assert r.errors[0].recoverable is False

    def test_document_id_is_generated(self):
        r1 = self._make_result()
        r2 = self._make_result()
        assert r1.document_id != r2.document_id

    def test_with_elements(self):
        el = DocumentElement(
            page_number=1,
            content="Hello",
            source_processor=SourceProcessor.DOCLING,
        )
        r = self._make_result(elements=[el])
        assert r.total_elements == 1

    def test_has_errors_with_recoverable_error(self):
        r = self._make_result(
            errors=[ProcessingError(error_type="warn", message="minor", recoverable=True)]
        )
        assert r.has_errors is True
        assert r.success is True  # recoverable error doesn't set success=False
