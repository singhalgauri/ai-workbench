"""
Test for backend.doc_read.ocr.paddle_ocr: OCRResult / run_ocr().

Exercises the REAL paddleocr library (installed in your env) against a
generated image with known text drawn on it, via Pillow.

KNOWN RISK, flagged before this was ever run: this code appears to target
the PaddleOCR 2.x API. You have paddleocr 3.7.0 installed, and PaddleOCR
3.x made breaking API changes vs 2.x — most notably `show_log` was removed
as a PaddleOCR() constructor kwarg, `use_angle_cls` was renamed to
`use_textline_orientation`, and the `.ocr(..., cls=True)` call signature /
return shape may also differ. This test could NOT be run against real
paddleocr where it was written (not installed there) — if test 1 fails
with a TypeError about `show_log` or `cls`, that confirms the API break;
paste the traceback back rather than assuming the test fixture is wrong.

Loads paddle_ocr.py directly by file path, bypassing backend/doc_read/__init__.py
(which also imports langgraph + docling + the vision module — not needed here).
"""

import sys
import tempfile
import shutil
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

import importlib.util  # noqa: E402

_OCR_PATH = REPO_ROOT / "backend" / "doc_read" / "ocr" / "paddle_ocr.py"
_spec = importlib.util.spec_from_file_location("paddle_ocr", _OCR_PATH)
paddle_ocr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(paddle_ocr)

run_ocr = paddle_ocr.run_ocr
OCRResult = paddle_ocr.OCRResult


PASS = []
FAIL = []
ERRORS = []


def check(name: str, condition: bool, detail: str = ""):
    if condition:
        PASS.append(name)
        print(f"  PASS  {name}")
    else:
        FAIL.append(name)
        print(f"  FAIL  {name}  {detail}")


def make_text_image(path: Path, text: str, size=(800, 200), font_size=60):
    from PIL import Image, ImageDraw, ImageFont
    img = Image.new("RGB", size, color="white")
    draw = ImageDraw.Draw(img)
    font = None
    for candidate in ["arial.ttf", "Arial.ttf"]:
        try:
            font = ImageFont.truetype(candidate, font_size)
            break
        except Exception:
            continue
    if font is None:
        try:
            font = ImageFont.load_default(size=font_size)
        except TypeError:
            font = ImageFont.load_default()
    draw.text((20, 60), text, fill="black", font=font)
    img.save(str(path))


def make_blank_image(path: Path, size=(400, 200)):
    from PIL import Image
    img = Image.new("RGB", size, color="white")
    img.save(str(path))


def main():
    work = Path(tempfile.mkdtemp(prefix="doc_read_ocr_test_"))

    # ---- 1. RuntimeError when PaddleOCR is unavailable ----
    # Do this FIRST, before any real engine has been lazily loaded, so the
    # module-level _ENGINE singleton is still None and this actually
    # exercises the fallback branch rather than returning a cached engine.
    print("1. run_ocr raises a clear RuntimeError when paddleocr is unavailable")
    original_paddleocr = paddle_ocr.PaddleOCR
    paddle_ocr.PaddleOCR = None
    paddle_ocr._ENGINE = None
    try:
        raised = False
        message = ""
        try:
            run_ocr("does_not_matter.png")
        except RuntimeError as e:
            raised = True
            message = str(e)
        check("raises RuntimeError (not a bare AttributeError)", raised)
        check(
            "error message explains paddleocr is not installed",
            "paddleocr is not installed" in message,
            message,
        )
    finally:
        paddle_ocr.PaddleOCR = original_paddleocr
        paddle_ocr._ENGINE = None  # let the next test lazily init for real

    # ---- 2. image with clear, large printed text ----
    print("\n2. run_ocr on an image with clear printed text")
    text_img = work / "invoice_text.png"
    make_text_image(text_img, "INVOICE 4471")
    try:
        result = run_ocr(str(text_img))
        check("returns an OCRResult instance", isinstance(result, OCRResult))
        check("text is a string", isinstance(result.text, str))
        check(
            "recognized text contains our known content (case-insensitive)",
            "invoice" in result.text.lower() or "4471" in result.text,
            repr(result.text),
        )
        check("lines is a list", isinstance(result.lines, list))
        check("at least one line detected", len(result.lines) >= 1, result.lines)
        if result.lines:
            line = result.lines[0]
            check("each line has a 'text' key", "text" in line, line)
            check("each line has a 'confidence' key", "confidence" in line, line)
            check("each line has a 'box' key", "box" in line, line)
        check(
            "mean_confidence is a float in [0, 1]",
            isinstance(result.mean_confidence, float) and 0.0 <= result.mean_confidence <= 1.0,
            result.mean_confidence,
        )
        check(
            "mean_confidence is rounded to 3 decimal places",
            result.mean_confidence == round(result.mean_confidence, 3),
        )
    except Exception as e:
        ERRORS.append(("text image", e))
        print(f"  ERROR running run_ocr on text image: {e!r}")

    # ---- 3. blank image, no text at all ----
    print("\n3. run_ocr on a blank image (no text)")
    blank_img = work / "blank.png"
    make_blank_image(blank_img)
    try:
        result = run_ocr(str(blank_img))
        check("returns an OCRResult instance", isinstance(result, OCRResult))
        check("text is empty (or near-empty) for a blank image", result.text.strip() == "", repr(result.text))
        check("lines is empty for a blank image", result.lines == [], result.lines)
        check(
            "mean_confidence is 0.0 when nothing was detected",
            result.mean_confidence == 0.0,
            result.mean_confidence,
        )
    except Exception as e:
        ERRORS.append(("blank image", e))
        print(f"  ERROR running run_ocr on blank image: {e!r}")

    # ---- summary ----
    print(f"\n{'='*50}")
    print(f"{len(PASS)} passed, {len(FAIL)} failed, {len(ERRORS)} unexpected errors")
    if FAIL:
        print("Failed checks:")
        for name in FAIL:
            print(f"  - {name}")
    if ERRORS:
        print("Unexpected errors (paste these back for a fix):")
        for label, e in ERRORS:
            print(f"  - [{label}] {type(e).__name__}: {e}")

    shutil.rmtree(work, ignore_errors=True)

    return 0 if not FAIL and not ERRORS else 1


if __name__ == "__main__":
    sys.exit(main())