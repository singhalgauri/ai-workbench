"""
End-to-end pipeline tests for native document processing.

All Docling model calls are mocked so these run without heavy dependencies.
Integration tests (marked) run real Docling.
"""

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from doc_read.pipeline.document_pipeline import process_document
from doc_read.schemas.document import DocumentType, SourceProcessor


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_mock_docling_doc(text="Hello World"):
    mock_doc = MagicMock()
    mock_doc.pages = {1: MagicMock(size=MagicMock(width=612.0, height=792.0))}
    item = MagicMock()
    item.text = text
    item.label = MagicMock(value="text")
    bbox = MagicMock(l=72, t=720, r=300, b=700)
    item.prov = [MagicMock(page_no=1, bbox=bbox)]
    mock_doc.texts = [item]
    mock_doc.tables = []
    mock_doc.pictures = []
    mock_doc.key_value_items = []
    return mock_doc


def _make_mock_conversion_result(mock_doc):
    from docling.datamodel.base_models import ConversionStatus
    result = MagicMock()
    result.document = mock_doc
    result.status = ConversionStatus.SUCCESS
    return result


# ---------------------------------------------------------------------------
# Unit tests
# ---------------------------------------------------------------------------


class TestPipelineNativeUnit:
    @patch("doc_read.parsing.docling_parser.DoclingParser._build_converter")
    def test_native_pdf_success(self, mock_build, native_pdf_path):
        mock_doc = _make_mock_docling_doc("This is a test document with plenty of text.")
        mock_converter = MagicMock()
        mock_converter.convert.return_value = _make_mock_conversion_result(mock_doc)
        mock_build.return_value = mock_converter

        # Use a low scanned_threshold so our small fixture is treated as native text
        from doc_read.ocr.ocr_config import OcrConfig
        config = OcrConfig(scanned_threshold=10)

        result = process_document(native_pdf_path, task="read", ocr_config=config)

        assert result.success is True
        assert result.filename == "native_sample.pdf"
        assert result.document_type == DocumentType.PDF
        assert result.task == "read"
        assert result.source_processor == SourceProcessor.DOCLING
        assert len(result.elements) >= 1

    @patch("doc_read.parsing.docling_parser.DoclingParser._build_converter")
    def test_result_has_page_metadata(self, mock_build, native_pdf_path):
        mock_doc = _make_mock_docling_doc("Long text " * 20)
        mock_converter = MagicMock()
        mock_converter.convert.return_value = _make_mock_conversion_result(mock_doc)
        mock_build.return_value = mock_converter

        from doc_read.ocr.ocr_config import OcrConfig
        config = OcrConfig(scanned_threshold=10)  # force native routing for small fixture

        result = process_document(native_pdf_path, ocr_config=config)
        assert len(result.pages) >= 1
        assert result.pages[0].page_number == 1
        assert result.pages[0].ocr_applied is False

    @patch("doc_read.parsing.docling_parser.DoclingParser._build_converter")
    def test_elements_have_no_ocr_confidence(self, mock_build, native_pdf_path):
        mock_doc = _make_mock_docling_doc("Some text")
        mock_converter = MagicMock()
        mock_converter.convert.return_value = _make_mock_conversion_result(mock_doc)
        mock_build.return_value = mock_converter

        from doc_read.ocr.ocr_config import OcrConfig
        config = OcrConfig(scanned_threshold=10)
        result = process_document(native_pdf_path, ocr_config=config)
        for el in result.elements:
            assert el.confidence is None

    @patch("doc_read.parsing.docling_parser.DoclingParser._build_converter")
    def test_docx_routes_native(self, mock_build, tmp_path):
        """DOCX files always route to native Docling regardless of text density."""
        docx_path = tmp_path / "sample.docx"
        docx_path.write_bytes(b"PK\x03\x04placeholder")  # Minimal DOCX-like bytes

        mock_doc = _make_mock_docling_doc("DOCX content")
        mock_converter = MagicMock()
        mock_converter.convert.return_value = _make_mock_conversion_result(mock_doc)
        mock_build.return_value = mock_converter

        result = process_document(docx_path)
        assert result.document_type == DocumentType.DOCX
        assert result.source_processor == SourceProcessor.DOCLING


# ---------------------------------------------------------------------------
# Integration test
# ---------------------------------------------------------------------------


@pytest.mark.integration
class TestPipelineNativeIntegration:
    def test_native_pdf_end_to_end(self, native_pdf_path):
        """Full pipeline with real Docling — no mocks."""
        from doc_read.ocr.ocr_config import OcrConfig
        # Use low threshold so our tiny fixture PDF isn't misrouted to OCR
        config = OcrConfig(scanned_threshold=10)
        result = process_document(native_pdf_path, task="read", ocr_config=config)
        # The pipeline should complete without an unrecoverable error
        # (Docling may find 0 elements in a minimal hand-crafted PDF — that's acceptable)
        assert result.document_type == DocumentType.PDF
        assert result.errors == [] or all(e.recoverable for e in result.errors)
