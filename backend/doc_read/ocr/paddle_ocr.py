"""
PaddleOCR wrapper for scanned pages, stamped/signed documents, and
photographs of text (inspection reports, field sheets, faxed drawings).
Runs entirely on-device — PaddleOCR's detection + recognition models are
part of the offline model bundle, no external calls.
"""

from dataclasses import dataclass
from typing import List, Dict, Any

try:
    from paddleocr import PaddleOCR
except ImportError:
    PaddleOCR = None  # lets this module be imported before paddleocr is installed

_ENGINE = None


def _get_engine():
    """Lazy singleton — loading the OCR model is expensive, do it once per process."""
    global _ENGINE
    if _ENGINE is None:
        if PaddleOCR is None:
            raise RuntimeError(
                "paddleocr is not installed in this environment. "
                "Install it as part of the offline model bundle."
            )
        _ENGINE = PaddleOCR(
            use_textline_orientation=True,  # replaces the removed use_angle_cls kwarg (paddleocr 3.x)
            lang="en",
            # Known upstream bug: paddlepaddle 3.3.x's default oneDNN/MKL-DNN CPU
            # path raises NotImplementedError (ConvertPirAttribute2RuntimeAttribute)
            # on this model stack. Do NOT remove this without confirming the bug
            # is fixed upstream — see PaddlePaddle/Paddle#77340 and
            # PaddlePaddle/PaddleOCR#18162.
            enable_mkldnn=False,
        )
    return _ENGINE


@dataclass
class OCRResult:
    text: str
    lines: List[Dict[str, Any]]
    mean_confidence: float


def run_ocr(image_or_pdf_path: str) -> OCRResult:
    engine = _get_engine()
    # paddleocr 3.x: no `cls` kwarg — textline orientation is set once on the
    # engine via use_textline_orientation, not passed per call.
    raw = engine.ocr(image_or_pdf_path)

    lines: List[Dict[str, Any]] = []
    confidences: List[float] = []
    text_chunks: List[str] = []

    for page in raw:
        if not page:
            continue

        rec_texts = page.get("rec_texts") or []
        rec_scores = page.get("rec_scores") or []
        rec_boxes = page.get("rec_boxes")
        # numpy array -> plain python lists, so this survives json.dumps later
        rec_boxes = rec_boxes.tolist() if hasattr(rec_boxes, "tolist") else (rec_boxes or [])

        for i, text in enumerate(rec_texts):
            conf = float(rec_scores[i]) if i < len(rec_scores) else 0.0
            box = rec_boxes[i] if i < len(rec_boxes) else None
            lines.append({"text": text, "confidence": conf, "box": box})
            confidences.append(conf)
            text_chunks.append(text)

    mean_conf = sum(confidences) / len(confidences) if confidences else 0.0

    return OCRResult(
        text="\n".join(text_chunks),
        lines=lines,
        mean_confidence=round(mean_conf, 3),
    )