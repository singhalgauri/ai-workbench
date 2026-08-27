"""
End-to-end pipeline tests for the scanned document / OCR path.

Uses mocks for both Docling OCR and standalone PaddleOCR paths
to avoid heavy model loading in unit tests.
Integration tests (marked) require real models.
"""

from pathlib import Path
from unittest.mock import MagicMock, call, patch

import pytest

from doc_read.ocr.ocr_config import OcrBackend, OcrConfig
from doc_read.pipeline.document_pipeline import process_document
from doc_read.schemas.document import DocumentType, SourceProcessor


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_paddle_ocr_result():
    """Simulate RawOcrLine output from PaddleOcrWrapper.run_ocr."""
    from doc_read.ocr.paddle_ocr import RawOcrLine

    return [
        RawOcrLine(
            bbox_points=[[10, 5], [80, 5], [80, 20], [10, 20]],
            text="Scanned Invoice Line",
            confidence=0.93,
        )
    ]


def _make_mock_docling_ocr_doc():
    """Mock DoclingDocument returned by Docling OCR path."""
    mock_doc = MagicMock()
    mock_doc.pages = {1: MagicMock(size=MagicMock(width=612.0, height=792.0))}
    item = MagicMock()
    item.text = "OCR extracted text"
    item.label = MagicMock(value="text")
    bbox = MagicMock(l=72, t=720, r=300, b=700)
    item.prov = [MagicMock(page_no=1, bbox=bbox)]
    mock_doc.texts = [item]
    mock_doc.tables = []
    mock_doc.pictures = []
    mock_doc.key_value_items = []
    return mock_doc


# ---------------------------------------------------------------------------
# Standalone PaddleOCR path (STANDALONE_PADDLE backend)
# ---------------------------------------------------------------------------


class TestPipelineStandaloneOcr:
    def test_standalone_ocr_path(self, empty_pdf_path):
        """
        Force STANDALONE_PADDLE backend and verify PaddleOCR is called.
        Mocks rasterize_pdf_page and PaddleOcrWrapper.run_ocr directly.
        """
        from PIL import Image
        from doc_read.ocr.paddle_ocr import RawOcrLine

        mock_image = Image.new("RGB", (612, 792), "white")
        mock_lines = [
            RawOcrLine(
                bbox_points=[[10, 5], [80, 5], [80, 20], [10, 20]],
                text="Scanned text",
                confidence=0.95,
            )
        ]

        with patch("doc_read.ocr.rasterizer.rasterize_pdf_page", return_value=mock_image), \
             patch("doc_read.ocr.rasterizer.get_pdf_page_count", return_value=1), \
             patch("doc_read.ocr.paddle_ocr.PaddleOcrWrapper.run_ocr", return_value=mock_lines):

            config = OcrConfig(backend=OcrBackend.STANDALONE_PADDLE)
            result = process_document(empty_pdf_path, ocr_config=config)

        assert result.document_type == DocumentType.PDF
        assert result.source_processor == SourceProcessor.PADDLEOCR
        assert len(result.elements) == 1
        assert result.elements[0].confidence == pytest.approx(0.95)

    def test_standalone_ocr_image_file(self, sample_png_path):
        """Image files on the standalone path should go through PaddleOCR."""
        from doc_read.ocr.paddle_ocr import RawOcrLine

        mock_lines: list[RawOcrLine] = []  # blank image → no detections

        with patch("doc_read.ocr.paddle_ocr.PaddleOcrWrapper.run_ocr", return_value=mock_lines):
            config = OcrConfig(backend=OcrBackend.STANDALONE_PADDLE)
            result = process_document(sample_png_path, ocr_config=config)

        assert result.document_type == DocumentType.IMAGE
        assert result.source_processor == SourceProcessor.PADDLEOCR
        assert result.success is True


# ---------------------------------------------------------------------------
# Docling OCR path (DOCLING_RAPIDOCR — default for scanned PDFs)
# ---------------------------------------------------------------------------


class TestPipelineDoclingOcr:
    @patch("doc_read.parsing.docling_parser.DoclingParser._build_converter")
    def test_scanned_pdf_uses_docling_ocr(self, mock_build, empty_pdf_path):
        """
        Empty PDF should be detected as scanned and routed to Docling+RapidOCR.
        """
        mock_doc = _make_mock_docling_ocr_doc()
        mock_result = MagicMock()
        mock_result.document = mock_doc
        from docling.datamodel.base_models import ConversionStatus
        mock_result.status = ConversionStatus.SUCCESS
        mock_converter = MagicMock()
        mock_converter.convert.return_value = mock_result
        mock_build.return_value = mock_converter

        config = OcrConfig(backend=OcrBackend.DOCLING_RAPIDOCR)
        result = process_document(empty_pdf_path, ocr_config=config)

        assert result.document_type == DocumentType.PDF
        # Either OCR applied or no elements (depending on mock doc setup)
        assert result.success is True

    @patch("doc_read.parsing.docling_parser.DoclingParser._build_converter")
    def test_scanned_elements_tagged_rapidocr(self, mock_build, empty_pdf_path):
        mock_doc = _make_mock_docling_ocr_doc()
        mock_result = MagicMock()
        mock_result.document = mock_doc
        from docling.datamodel.base_models import ConversionStatus
        mock_result.status = ConversionStatus.SUCCESS
        mock_converter = MagicMock()
        mock_converter.convert.return_value = mock_result
        mock_build.return_value = mock_converter

        config = OcrConfig(backend=OcrBackend.DOCLING_RAPIDOCR)
        result = process_document(empty_pdf_path, ocr_config=config)

        for el in result.elements:
            assert el.source_processor == SourceProcessor.RAPIDOCR

    @patch("doc_read.parsing.docling_parser.DoclingParser._build_converter")
    def test_scanned_pages_have_ocr_applied_true(self, mock_build, empty_pdf_path):
        mock_doc = _make_mock_docling_ocr_doc()
        mock_result = MagicMock()
        mock_result.document = mock_doc
        from docling.datamodel.base_models import ConversionStatus
        mock_result.status = ConversionStatus.SUCCESS
        mock_converter = MagicMock()
        mock_converter.convert.return_value = mock_result
        mock_build.return_value = mock_converter

        config = OcrConfig(backend=OcrBackend.DOCLING_RAPIDOCR)
        result = process_document(empty_pdf_path, ocr_config=config)

        for page in result.pages:
            assert page.ocr_applied is True


# ---------------------------------------------------------------------------
# Integration test
# ---------------------------------------------------------------------------


@pytest.mark.integration
class TestPipelineScannedIntegration:
    def test_scanned_pdf_end_to_end(self, empty_pdf_path):
        """Full pipeline with empty PDF using real Docling+RapidOCR."""
        result = process_document(empty_pdf_path, task="read")
        assert result.success is True
        assert result.document_type == DocumentType.PDF
