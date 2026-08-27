"""
Tests for parsing/docling_parser.py

Unit tests use mocks to avoid loading Docling's heavy models.
Integration tests (marked with @pytest.mark.integration) run real Docling.
"""

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from doc_read.parsing.docling_parser import DoclingParseError, DoclingParser


# ---------------------------------------------------------------------------
# Unit tests (mocked)
# ---------------------------------------------------------------------------


class TestDoclingParserUnit:
    def _make_mock_docling_doc(self):
        """Build a minimal mock DoclingDocument."""
        mock_doc = MagicMock()
        mock_doc.pages = {
            1: MagicMock(size=MagicMock(width=612.0, height=792.0))
        }
        # texts is a list of items
        mock_item = MagicMock()
        mock_item.text = "Hello World"
        mock_item.label = MagicMock(value="text")
        mock_prov = MagicMock(page_no=1, bbox=MagicMock(l=72, t=720, r=300, b=700))
        mock_item.prov = [mock_prov]
        mock_doc.texts = [mock_item]
        mock_doc.tables = []
        mock_doc.pictures = []
        mock_doc.key_value_items = []
        return mock_doc

    def _make_mock_result(self, mock_doc):
        from docling.datamodel.base_models import ConversionStatus
        mock_result = MagicMock()
        mock_result.document = mock_doc
        mock_result.status = ConversionStatus.SUCCESS
        return mock_result

    @patch("doc_read.parsing.docling_parser.DoclingParser._build_converter")
    def test_parse_returns_docling_doc(self, mock_build, native_pdf_path):
        mock_doc = self._make_mock_docling_doc()
        mock_result = self._make_mock_result(mock_doc)
        mock_converter = MagicMock()
        mock_converter.convert.return_value = mock_result
        mock_build.return_value = mock_converter

        parser = DoclingParser()
        doc = parser.parse(native_pdf_path)
        assert doc is mock_doc
        mock_converter.convert.assert_called_once_with(str(native_pdf_path))

    @patch("doc_read.parsing.docling_parser.DoclingParser._build_converter")
    def test_parse_with_page_sizes(self, mock_build, native_pdf_path):
        mock_doc = self._make_mock_docling_doc()
        mock_result = self._make_mock_result(mock_doc)
        mock_converter = MagicMock()
        mock_converter.convert.return_value = mock_result
        mock_build.return_value = mock_converter

        parser = DoclingParser()
        doc, page_sizes = parser.parse_with_page_sizes(native_pdf_path)
        assert 1 in page_sizes
        assert page_sizes[1] == (612.0, 792.0)

    def test_parse_raises_on_missing_file(self, nonexistent_path):
        parser = DoclingParser()
        with pytest.raises(FileNotFoundError):
            parser.parse(nonexistent_path)

    @patch("doc_read.parsing.docling_parser.DoclingParser._build_converter")
    def test_parse_raises_docling_error_on_failure(self, mock_build, native_pdf_path):
        mock_converter = MagicMock()
        mock_converter.convert.side_effect = RuntimeError("Docling internal error")
        mock_build.return_value = mock_converter

        parser = DoclingParser()
        with pytest.raises(DoclingParseError) as exc_info:
            parser.parse(native_pdf_path)
        assert "Docling internal error" in str(exc_info.value)

    @patch("doc_read.parsing.docling_parser.DoclingParser._build_converter")
    def test_parse_raises_when_doc_is_none(self, mock_build, native_pdf_path):
        from docling.datamodel.base_models import ConversionStatus
        mock_result = MagicMock()
        mock_result.document = None
        mock_result.status = ConversionStatus.SUCCESS
        mock_converter = MagicMock()
        mock_converter.convert.return_value = mock_result
        mock_build.return_value = mock_converter

        parser = DoclingParser()
        with pytest.raises(DoclingParseError, match="None document"):
            parser.parse(native_pdf_path)

    def test_converter_is_lazy(self):
        """_converter should be None until parse() is called."""
        parser = DoclingParser()
        assert parser._converter is None

    def test_ocr_mode_flag_stored(self):
        parser = DoclingParser(enable_ocr=True)
        assert parser._enable_ocr is True


# ---------------------------------------------------------------------------
# Integration test (real Docling)
# ---------------------------------------------------------------------------


@pytest.mark.integration
class TestDoclingParserIntegration:
    """
    These tests run real Docling and require it to be installed.
    Run with: pytest -m integration
    """

    def test_parse_native_pdf(self, native_pdf_path):
        parser = DoclingParser(enable_ocr=False)
        doc = parser.parse(native_pdf_path)
        # DoclingDocument should have a texts or pages attribute
        assert doc is not None

    def test_parse_with_page_sizes_native(self, native_pdf_path):
        parser = DoclingParser(enable_ocr=False)
        doc, page_sizes = parser.parse_with_page_sizes(native_pdf_path)
        assert isinstance(page_sizes, dict)
        assert len(page_sizes) >= 1
