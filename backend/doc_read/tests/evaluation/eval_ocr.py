"""
OCR Evaluation Script

Runs PaddleOCR on evaluation sample images and reports CER/WER
against the manually transcribed ground truth in ground_truth.json.

Usage:
    python tests/evaluation/eval_ocr.py
    python tests/evaluation/eval_ocr.py --file samples/invoice_scan_page1.png
    python tests/evaluation/eval_ocr.py --verbose

Requires:
    pip install rapidfuzz paddleocr paddlepaddle pillow
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

# Allow running from any directory within the project
_EVAL_DIR = Path(__file__).parent
_TESTS_DIR = _EVAL_DIR.parent
_MODULE_DIR = _TESTS_DIR.parent
sys.path.insert(0, str(_MODULE_DIR.parent))  # backend/

logging.basicConfig(level=logging.WARNING)


def _compute_cer(prediction: str, reference: str) -> float:
    """Character Error Rate using rapidfuzz."""
    try:
        from rapidfuzz.distance import Levenshtein  # type: ignore[import]
    except ImportError:
        raise ImportError("rapidfuzz is required: pip install rapidfuzz")

    if not reference:
        return 0.0 if not prediction else 1.0

    distance = Levenshtein.distance(prediction, reference)
    return distance / len(reference)


def _compute_wer(prediction: str, reference: str) -> float:
    """Word Error Rate using rapidfuzz at word level."""
    try:
        from rapidfuzz.distance import Levenshtein  # type: ignore[import]
    except ImportError:
        raise ImportError("rapidfuzz is required: pip install rapidfuzz")

    ref_words = reference.split()
    pred_words = prediction.split()

    if not ref_words:
        return 0.0 if not pred_words else 1.0

    distance = Levenshtein.distance(pred_words, pred_words)
    # Compare word lists as sequences
    from rapidfuzz import distance as rfd  # type: ignore[import]

    distance = rfd.Levenshtein.distance(pred_words, ref_words)
    return distance / len(ref_words)


def _run_ocr_on_image(image_path: Path) -> str:
    """Run PaddleOCR on an image and return concatenated text."""
    from doc_read.ocr.paddle_ocr import PaddleOcrWrapper
    from PIL import Image

    image = Image.open(image_path).convert("RGB")
    wrapper = PaddleOcrWrapper(lang="en", use_gpu=False)
    lines = wrapper.run_ocr(image)
    return "\n".join(line.text for line in lines)


def evaluate(
    ground_truth_path: Path,
    samples_dir: Path,
    filter_file: str | None = None,
    verbose: bool = False,
) -> list[dict]:
    """Run evaluation and return list of per-sample result dicts."""
    with open(ground_truth_path, encoding="utf-8") as f:
        entries = json.load(f)

    results = []
    for entry in entries:
        filename = entry["filename"]
        expected = entry["expected_text"]
        image_path = samples_dir.parent / filename  # relative to evaluation dir

        if filter_file and Path(filename).name != filter_file:
            continue

        if not image_path.exists():
            print(f"  [SKIP] {filename} — image not found at {image_path}")
            results.append(
                {
                    "filename": filename,
                    "status": "skipped",
                    "cer": None,
                    "wer": None,
                }
            )
            continue

        try:
            prediction = _run_ocr_on_image(image_path)
            cer = _compute_cer(prediction, expected)
            wer = _compute_wer(prediction, expected)

            status = "PASS" if cer < 0.10 else "FAIL"
            result = {
                "filename": filename,
                "status": status,
                "cer": cer,
                "wer": wer,
                "expected": expected,
                "predicted": prediction,
            }
            results.append(result)

            print(f"  [{status}] {filename}")
            print(f"         CER={cer:.4f}  WER={wer:.4f}")
            if verbose:
                print(f"         Expected:  {expected[:80]!r}")
                print(f"         Predicted: {prediction[:80]!r}")

        except Exception as exc:
            print(f"  [ERROR] {filename}: {exc}")
            results.append(
                {
                    "filename": filename,
                    "status": "error",
                    "cer": None,
                    "wer": None,
                    "error": str(exc),
                }
            )

    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="OCR evaluation against ground truth")
    parser.add_argument(
        "--file",
        default=None,
        help="Evaluate a single sample file (basename only)",
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Print expected and predicted text for each sample",
    )
    args = parser.parse_args()

    gt_path = _EVAL_DIR / "ground_truth.json"
    samples_dir = _EVAL_DIR / "samples"

    print("\n=== OCR Evaluation ===\n")
    results = evaluate(gt_path, samples_dir, filter_file=args.file, verbose=args.verbose)

    evaluated = [r for r in results if r["status"] not in ("skipped", "error")]
    if evaluated:
        avg_cer = sum(r["cer"] for r in evaluated) / len(evaluated)
        avg_wer = sum(r["wer"] for r in evaluated) / len(evaluated)
        passed = sum(1 for r in evaluated if r["status"] == "PASS")
        print(f"\n--- Summary ---")
        print(f"Evaluated: {len(evaluated)} samples")
        print(f"Passed:    {passed}/{len(evaluated)}")
        print(f"Avg CER:   {avg_cer:.4f}")
        print(f"Avg WER:   {avg_wer:.4f}")
    else:
        print("No samples were evaluated (all skipped or errored).")
        print(f"Place sample images under: {samples_dir}/")


if __name__ == "__main__":
    main()
