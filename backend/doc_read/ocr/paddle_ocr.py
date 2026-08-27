"""
Standalone PaddleOCR wrapper — compatible with PaddleOCR v2.x and v3.x.

PaddleOCR 3.0 introduced breaking API changes:
  - Constructor: `use_gpu` → `device='gpu'`, removed `use_angle_cls`/`show_log`
  - `.ocr()` deprecated → use `.predict()`
  - Result format changed from nested lists to result objects with attributes

This wrapper abstracts both API versions so the rest of the pipeline is unaffected.

Result object attributes in v3:
  result.rec_texts   → list[str]          recognised text per line
  result.rec_scores  → list[float]        confidence per line
  result.rec_polys   → list[ndarray]      (N,4,2) polygon per line

V2 output format (for reference):
  [
      [
          [ [[x1,y1],[x2,y2],[x3,y3],[x4,y4]],  ("text", confidence) ],
          ...
      ]
  ]
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from PIL import Image

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------


class OcrProcessingError(RuntimeError):
    """Raised when PaddleOCR fails to process an image."""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(f"OCR processing failed: {reason}")


# ---------------------------------------------------------------------------
# Typed raw result
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RawOcrLine:
    """
    A single text line detected by PaddleOCR.

    bbox_points: four corners of the detected text region in pixel space,
                 ordered top-left → top-right → bottom-right → bottom-left.
                 Each point is [x, y].
    text:        Recognised text string.
    confidence:  Recognition confidence in [0.0, 1.0].
    """

    bbox_points: list[list[float]]  # [[x1,y1],[x2,y2],[x3,y3],[x4,y4]]
    text: str
    confidence: float


# ---------------------------------------------------------------------------
# Wrapper
# ---------------------------------------------------------------------------


class PaddleOcrWrapper:
    """
    Lazy-initialising wrapper around PaddleOCR (supports v2.x and v3.x).

    Args:
        lang:         Language code, e.g. 'en', 'ch', 'fr'.
        use_gpu:      Enable GPU inference. In v3 this maps to device='gpu'.
        use_angle_cls:
                      Enable text-angle classifier (v2 only; ignored in v3).
    """

    def __init__(
        self,
        lang: str = "en",
        use_gpu: bool = False,
        use_angle_cls: bool = True,
    ) -> None:
        self._lang = lang
        self._use_gpu = use_gpu
        self._use_angle_cls = use_angle_cls
        self._ocr: Any = None  # Lazy init
        self._api_version: int = 0  # 2 or 3, detected at init time

    # ------------------------------------------------------------------
    # Private
    # ------------------------------------------------------------------

    def _ensure_loaded(self) -> None:
        """Load PaddleOCR models on first call.

        Tries PaddleOCR v3.x constructor first (device=, no use_gpu/use_angle_cls),
        then falls back to v2.x constructor.
        """
        if self._ocr is not None:
            return

        try:
            from paddleocr import PaddleOCR  # type: ignore[import]
        except ImportError as exc:
            raise OcrProcessingError(
                "paddleocr is not installed. Run: pip install paddleocr paddlepaddle"
            ) from exc

        device = "gpu" if self._use_gpu else "cpu"

        # --- Try PaddleOCR v3.x API ---
        try:
            logger.info(
                "Loading PaddleOCR v3 (lang=%s, device=%s) — first call may be slow",
                self._lang,
                device,
            )
            # enable_mkldnn=False avoids oneDNN runtime errors on CPUs where
            # MKL-DNN operator support is incomplete (ConvertPirAttribute2RuntimeAttribute)
            self._ocr = PaddleOCR(lang=self._lang, device=device, enable_mkldnn=False)
            self._api_version = 3
            logger.info("PaddleOCR v3 loaded successfully")
            return
        except TypeError:
            # device= not accepted → probably v2
            logger.debug("PaddleOCR v3 init failed, trying v2 API")
        except ValueError as exc:
            # Unknown argument error from v3's parse_common_args
            if "Unknown argument" in str(exc):
                logger.debug("PaddleOCR rejected 'device' arg, trying v2 API")
            else:
                raise OcrProcessingError(f"Failed to initialise PaddleOCR: {exc}") from exc
        except Exception as exc:
            raise OcrProcessingError(f"Failed to initialise PaddleOCR: {exc}") from exc

        # --- Fall back to PaddleOCR v2.x API ---
        try:
            logger.info(
                "Loading PaddleOCR v2 (lang=%s, gpu=%s, angle_cls=%s) — first call may be slow",
                self._lang,
                self._use_gpu,
                self._use_angle_cls,
            )
            self._ocr = PaddleOCR(
                use_angle_cls=self._use_angle_cls,
                lang=self._lang,
                use_gpu=self._use_gpu,
                show_log=False,
            )
            self._api_version = 2
            logger.info("PaddleOCR v2 loaded successfully")
            return
        except Exception as exc:
            raise OcrProcessingError(f"Failed to initialise PaddleOCR: {exc}") from exc

    @staticmethod
    def _parse_v3_result(results: Any) -> list[RawOcrLine]:
        """
        Parse PaddleOCR v3 predict() output into RawOcrLine objects.

        v3 returns a list of result objects (one per image). Each result has:
          .rec_texts   : list[str]
          .rec_scores  : list[float]
          .rec_polys   : list[ndarray shape (4,2)]  — pixel-space polygon
        """
        lines: list[RawOcrLine] = []
        if not results:
            return lines

        for result in results:
            texts = getattr(result, "rec_texts", None) or []
            scores = getattr(result, "rec_scores", None) or []
            polys = getattr(result, "rec_polys", None) or []

            for text, score, poly in zip(texts, scores, polys):
                if not text or not text.strip():
                    continue
                try:
                    # poly is ndarray shape (4,2) or list of 4 [x,y] points
                    bbox_points = [[float(pt[0]), float(pt[1])] for pt in poly]
                    if len(bbox_points) != 4:
                        logger.warning("Skipping line with unexpected polygon shape: %s", poly)
                        continue
                    lines.append(
                        RawOcrLine(
                            bbox_points=bbox_points,
                            text=text,
                            confidence=float(score),
                        )
                    )
                except (IndexError, TypeError, ValueError) as exc:
                    logger.warning("Skipping unparseable v3 OCR result: %s", exc)

        return lines

    @staticmethod
    def _parse_v2_result(raw_result: Any) -> list[RawOcrLine]:
        """
        Parse PaddleOCR v2 ocr() output into RawOcrLine objects.

        v2 returns: [ [ [bbox_points, (text, confidence)], ... ] ]
        """
        if raw_result is None:
            return []

        lines: list[RawOcrLine] = []
        for page in raw_result:
            if page is None:
                continue
            for entry in page:
                try:
                    bbox_points = entry[0]   # [[x1,y1],[x2,y2],[x3,y3],[x4,y4]]
                    text = entry[1][0]        # str
                    confidence = float(entry[1][1])

                    if not (isinstance(bbox_points, list) and len(bbox_points) == 4):
                        logger.warning("Skipping malformed bbox entry: %s", entry)
                        continue
                    if not text or not text.strip():
                        continue

                    lines.append(
                        RawOcrLine(
                            bbox_points=bbox_points,
                            text=text,
                            confidence=confidence,
                        )
                    )
                except (IndexError, TypeError, ValueError) as exc:
                    logger.warning("Skipping unparseable v2 OCR entry %s: %s", entry, exc)

        return lines

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def run_ocr(self, image: Image.Image) -> list[RawOcrLine]:
        """
        Run PaddleOCR on a PIL Image and return typed line results.

        Args:
            image: A PIL Image (RGB or grayscale).

        Returns:
            A list of RawOcrLine objects; empty list if no text is found.

        Raises:
            OcrProcessingError: if PaddleOCR fails to process the image.
        """
        self._ensure_loaded()

        import numpy as np  # type: ignore[import]

        try:
            img_array = np.array(image)

            if self._api_version == 3:
                # v3: use predict(), which accepts numpy arrays directly
                raw = self._ocr.predict(img_array)
                lines = self._parse_v3_result(raw)
            else:
                # v2: use ocr() with cls flag
                raw = self._ocr.ocr(img_array, cls=self._use_angle_cls)
                lines = self._parse_v2_result(raw)

            logger.debug("PaddleOCR extracted %d text lines", len(lines))
            return lines

        except OcrProcessingError:
            raise
        except Exception as exc:
            raise OcrProcessingError(str(exc)) from exc
