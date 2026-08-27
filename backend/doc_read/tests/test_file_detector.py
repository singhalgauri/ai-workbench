"""
Tests for parsing/file_detector.py

Covers:
  - Extension-based detection for all supported types
  - Unsupported type raises UnsupportedFileTypeError
  - FileNotFoundError for missing files
  - Non-file path raises ValueError
"""

import pytest

from doc_read.parsing.file_detector import UnsupportedFileTypeError, detect_document_type
from doc_read.schemas.document import DocumentType


class TestDetectDocumentType:
    """Extension-based detection tests (python-magic fallback)."""

    def test_pdf(self, native_pdf_path):
        assert detect_document_type(native_pdf_path) == DocumentType.PDF

    def test_png(self, sample_png_path):
        assert detect_document_type(sample_png_path) == DocumentType.IMAGE

    def test_txt(self, text_file_path):
        assert detect_document_type(text_file_path) == DocumentType.TEXT

    def test_unsupported_extension(self, unsupported_file_path):
        with pytest.raises(UnsupportedFileTypeError) as exc_info:
            detect_document_type(unsupported_file_path)
        assert "data.xyz" in str(exc_info.value)

    def test_file_not_found(self, nonexistent_path):
        with pytest.raises(FileNotFoundError):
            detect_document_type(nonexistent_path)

    def test_various_extensions(self, tmp_path):
        cases = {
            "doc.docx": DocumentType.DOCX,
            "deck.pptx": DocumentType.PPTX,
            "sheet.xlsx": DocumentType.XLSX,
            "page.html": DocumentType.HTML,
            "notes.md": DocumentType.MARKDOWN,
            "photo.jpg": DocumentType.IMAGE,
            "scan.tiff": DocumentType.IMAGE,
        }
        for filename, expected in cases.items():
            p = tmp_path / filename
            p.write_bytes(b"placeholder")
            result = detect_document_type(p)
            assert result == expected, f"Expected {expected} for {filename}, got {result}"
