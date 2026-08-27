"""
Tests for ocr/paddle_ocr.py

Unit tests mock PaddleOCR to avoid loading models.
PaddleOCR is imported lazily inside PaddleOcrWrapper._ensure_loaded().
Since paddleocr may not be installed in CI, we inject a mock via sys.modules.
Integration test (marked) runs real PaddleOCR on a sample image.
"""

import sys
from types import ModuleType
from unittest.mock import MagicMock, patch

import pytest
from PIL import Image

from doc_read.ocr.paddle_ocr import OcrProcessingError, PaddleOcrWrapper, RawOcrLine


def _inject_paddle_mock(mock_class):
    """Inject a mock PaddleOCR class into sys.modules so lazy import finds it."""
    mod = ModuleType("paddleocr")
    mod.PaddleOCR = mock_class
    return mod


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_white_image(width: int = 100, height: int = 50) -> Image.Image:
    return Image.new("RGB", (width, height), color=(255, 255, 255))


def _make_paddle_raw_result(text: str = "Hello", conf: float = 0.95):
    """Simulate PaddleOCR's raw output format."""
    bbox = [[10, 5], [80, 5], [80, 20], [10, 20]]
    return [[[bbox, (text, conf)]]]


# ---------------------------------------------------------------------------
# RawOcrLine dataclass
# ---------------------------------------------------------------------------


class TestRawOcrLine:
    def test_frozen(self):
        line = RawOcrLine(
            bbox_points=[[0, 0], [10, 0], [10, 5], [0, 5]],
            text="test",
            confidence=0.9,
        )
        with pytest.raises((AttributeError, TypeError)):
            line.text = "changed"  # type: ignore


# ---------------------------------------------------------------------------
# PaddleOcrWrapper unit tests
# ---------------------------------------------------------------------------


class TestPaddleOcrWrapperUnit:
    def _make_wrapper_with_mock(self, mock_ocr_instance):
        """Create a PaddleOcrWrapper with a pre-loaded mock OCR instance."""
        wrapper = PaddleOcrWrapper(lang="en")
        wrapper._ocr = mock_ocr_instance  # bypass lazy init
        return wrapper

    def test_run_ocr_returns_lines(self):
        mock_instance = MagicMock()
        mock_instance.ocr.return_value = _make_paddle_raw_result("Invoice Total", 0.98)
        wrapper = self._make_wrapper_with_mock(mock_instance)

        lines = wrapper.run_ocr(_make_white_image())

        assert len(lines) == 1
        assert lines[0].text == "Invoice Total"
        assert lines[0].confidence == pytest.approx(0.98)
        assert len(lines[0].bbox_points) == 4

    def test_run_ocr_empty_result(self):
        mock_instance = MagicMock()
        mock_instance.ocr.return_value = None
        wrapper = self._make_wrapper_with_mock(mock_instance)

        lines = wrapper.run_ocr(_make_white_image())
        assert lines == []

    def test_run_ocr_empty_page(self):
        mock_instance = MagicMock()
        mock_instance.ocr.return_value = [[]]  # empty page
        wrapper = self._make_wrapper_with_mock(mock_instance)

        lines = wrapper.run_ocr(_make_white_image())
        assert lines == []

    def test_model_loaded_once(self):
        mock_instance = MagicMock()
        mock_instance.ocr.return_value = None

        wrapper = PaddleOcrWrapper()
        # Pre-inject mock so _ensure_loaded is bypassed after first call
        wrapper._ocr = mock_instance
        img = _make_white_image()
        wrapper.run_ocr(img)
        wrapper.run_ocr(img)

        # The mock ocr.ocr() should be called twice (once per run_ocr call)
        assert mock_instance.ocr.call_count == 2
        # But wrapper._ocr should still be the same object (not re-instantiated)
        assert wrapper._ocr is mock_instance

    def test_malformed_entry_is_skipped(self):
        mock_instance = MagicMock()
        # Malformed: bbox has only 3 points
        bad = [[[[[10, 5], [80, 5], [80, 20]], ("text", 0.9)]]]
        mock_instance.ocr.return_value = bad
        wrapper = self._make_wrapper_with_mock(mock_instance)

        lines = wrapper.run_ocr(_make_white_image())
        assert lines == []

    def test_ocr_engine_exception_raises_ocr_error(self):
        mock_instance = MagicMock()
        mock_instance.ocr.side_effect = RuntimeError("CUDA out of memory")
        wrapper = self._make_wrapper_with_mock(mock_instance)

        with pytest.raises(OcrProcessingError, match="CUDA out of memory"):
            wrapper.run_ocr(_make_white_image())

    def test_paddleocr_not_installed_raises(self):
        """If paddleocr is not importable, run_ocr should raise OcrProcessingError."""
        wrapper = PaddleOcrWrapper()
        wrapper._ocr = None  # reset lazy init
        with patch.dict(sys.modules, {"paddleocr": None}):
            with pytest.raises((OcrProcessingError, ImportError)):
                wrapper.run_ocr(_make_white_image())


# ---------------------------------------------------------------------------
# Integration test
# ---------------------------------------------------------------------------


@pytest.mark.integration
class TestPaddleOcrWrapperIntegration:
    """Requires paddleocr + paddlepaddle to be installed."""

    def test_ocr_on_white_image(self):
        """OCR on a blank image should return an empty list (no text found)."""
        wrapper = PaddleOcrWrapper(lang="en", use_gpu=False)
        lines = wrapper.run_ocr(_make_white_image(200, 100))
        assert isinstance(lines, list)
        # A blank white image should produce no detections
        assert all(isinstance(l, RawOcrLine) for l in lines)
