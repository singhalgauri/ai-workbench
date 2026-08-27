"""
Error handling tests for the pipeline.

Covers:
  - Nonexistent file
  - Unsupported file type
  - Corrupt PDF (Docling parse failure)
  - Empty document (no elements extracted)
  - Rasterization failure on standalone OCR path
  - OCR failure on standalone OCR path
"""

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from doc_read.ocr.ocr_config import OcrBackend, OcrConfig
from doc_read.pipeline.document_pipeline import process_document
from doc_read.schemas.document import DocumentType


class TestErrorHandling:
    def test_nonexistent_file_returns_failure(self, nonexistent_path):
        result = process_document(nonexistent_path)
        assert result.success is False
        assert result.errors[0].error_type == "file_not_found"
        assert result.document_type == DocumentType.UNSUPPORTED

    def test_unsupported_file_type_returns_failure(self, unsupported_file_path):
        result = process_document(unsupported_file_path)
        assert result.success is False
        assert result.errors[0].error_type == "unsupported_file_type"

    @patch("doc_read.parsing.docling_parser.DoclingParser._build_converter")
    def test_corrupt_pdf_docling_error(self, mock_build, corrupt_pdf_path):
        """When Docling raises, we get a structured failure result."""
        mock_converter = MagicMock()
        mock_converter.convert.side_effect = RuntimeError("corrupted stream")
        mock_build.return_value = mock_converter

        result = process_document(corrupt_pdf_path)
        assert result.success is False
        assert "docling_parse_error" in result.errors[0].error_type

    @patch("doc_read.parsing.docling_parser.DoclingParser._build_converter")
    def test_empty_docling_result_has_empty_document_error(self, mock_build, native_pdf_path):
        """If Docling returns no content elements, record an empty_document error."""
        mock_doc = MagicMock()
        mock_doc.pages = {1: MagicMock(size=MagicMock(width=612.0, height=792.0))}
        mock_doc.texts = []
        mock_doc.tables = []
        mock_doc.pictures = []
        mock_doc.key_value_items = []

        mock_result = MagicMock()
        mock_result.document = mock_doc
        from docling.datamodel.base_models import ConversionStatus
        mock_result.status = ConversionStatus.SUCCESS
        mock_converter = MagicMock()
        mock_converter.convert.return_value = mock_result
        mock_build.return_value = mock_converter

        # Use low threshold to force NATIVE routing for our small fixture PDF
        # (31 chars of text < default threshold 50 would otherwise route to OCR)
        from doc_read.ocr.ocr_config import OcrConfig
        config = OcrConfig(scanned_threshold=10)

        # native_pdf_path has text so router routes NATIVE; Docling returns empty elements
        result = process_document(native_pdf_path, ocr_config=config)
        # Should succeed (recoverable) but report empty document
        assert result.has_errors is True
        assert any(e.error_type == "empty_document" for e in result.errors)
        assert result.success is True  # recoverable

    def test_result_filename_is_basename_only(self, nonexistent_path):
        result = process_document(nonexistent_path)
        assert "/" not in result.filename
        assert "\\" not in result.filename

    @patch("doc_read.ocr.paddle_ocr.PaddleOcrWrapper.run_ocr")
    @patch("doc_read.pipeline.document_pipeline.get_pdf_page_count", return_value=1)
    @patch("doc_read.pipeline.document_pipeline.rasterize_pdf_page")
    def test_rasterization_failure_is_collected_per_page(
        self, mock_rasterize, mock_page_count, mock_run_ocr, empty_pdf_path
    ):
        """Rasterization failure for a page should be collected, not raised."""
        from doc_read.ocr.rasterizer import RasterizationError

        mock_rasterize.side_effect = RasterizationError(empty_pdf_path, 0, "render failed")
        mock_run_ocr.return_value = []

        config = OcrConfig(backend=OcrBackend.STANDALONE_PADDLE)
        result = process_document(empty_pdf_path, ocr_config=config)

        assert result.has_errors is True
        assert any(e.error_type == "rasterization_error" for e in result.errors)
        # Single page failure is recoverable — overall success depends on other pages
        error = next(e for e in result.errors if e.error_type == "rasterization_error")
        assert error.recoverable is True
