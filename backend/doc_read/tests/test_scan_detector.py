"""
Tests for ocr/scan_detector.py

Covers:
  - is_page_scanned: native-text page, blank page, threshold boundary
  - is_document_scanned: mixed pages, all scanned, all native
"""

import pytest

from doc_read.ocr.scan_detector import is_document_scanned, is_page_scanned


class TestIsPageScanned:
    def test_blank_page_is_scanned(self):
        assert is_page_scanned("") is True

    def test_whitespace_only_is_scanned(self):
        assert is_page_scanned("   \n\t  ") is True

    def test_long_text_is_not_scanned(self):
        text = "A" * 200
        assert is_page_scanned(text) is False

    def test_exactly_at_threshold_is_not_scanned(self):
        # 50 printable chars, threshold=50 → NOT scanned (count >= threshold)
        text = "A" * 50
        assert is_page_scanned(text, threshold=50) is False

    def test_one_below_threshold_is_scanned(self):
        text = "A" * 49
        assert is_page_scanned(text, threshold=50) is True

    def test_custom_threshold(self):
        text = "Hello"  # 5 chars
        assert is_page_scanned(text, threshold=10) is True
        assert is_page_scanned(text, threshold=3) is False

    def test_page_with_only_numbers(self):
        text = "1234567890" * 10  # 100 chars
        assert is_page_scanned(text) is False

    def test_unicode_text(self):
        # Unicode chars that are in string.printable won't be counted,
        # but basic ASCII will be
        text = "Hello World " * 5
        assert is_page_scanned(text) is False


class TestIsDocumentScanned:
    def test_all_scanned(self):
        pages = ["", "", ""]
        assert is_document_scanned(pages) is True

    def test_all_native(self):
        pages = ["A" * 200, "B" * 200, "C" * 200]
        assert is_document_scanned(pages) is False

    def test_empty_page_list(self):
        assert is_document_scanned([]) is False

    def test_majority_scanned(self):
        # 3 scanned, 2 native → 60% scanned → True (>= 0.5)
        pages = ["", "", "", "A" * 200, "B" * 200]
        assert is_document_scanned(pages) is True

    def test_exactly_half_scanned(self):
        # 2 scanned, 2 native → 50% → True (>= 0.5)
        pages = ["", "", "A" * 200, "B" * 200]
        assert is_document_scanned(pages) is True

    def test_minority_scanned(self):
        # 1 scanned, 4 native → 20% → False
        pages = ["", "A" * 200, "B" * 200, "C" * 200, "D" * 200]
        assert is_document_scanned(pages) is False

    def test_custom_ratio(self):
        # 1 of 3 scanned = 33%, with ratio=0.25 → True
        pages = ["", "A" * 200, "B" * 200]
        assert is_document_scanned(pages, scanned_page_ratio=0.25) is True
        assert is_document_scanned(pages, scanned_page_ratio=0.5) is False
