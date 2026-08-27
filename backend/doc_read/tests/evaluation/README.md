# OCR Evaluation

This directory contains the minimal evaluation dataset and script for
regression-testing OCR output quality.

## Purpose

- Detect regressions when updating PaddleOCR models or configuration
- Provide a repeatable CER/WER baseline for the English OCR path
- Ground truth was manually transcribed from real scanned document pages

## Contents

| File | Description |
|---|---|
| `ground_truth.json` | Manually transcribed text for each evaluation page |
| `eval_ocr.py` | Script that runs OCR and reports CER + WER |

## Running

```bash
cd backend/doc_read
python tests/evaluation/eval_ocr.py
```

Or for a single file:

```bash
python tests/evaluation/eval_ocr.py --file tests/evaluation/samples/invoice_scan.png
```

## Metrics

- **CER** (Character Error Rate): `edit_distance(prediction, reference) / len(reference)`
- **WER** (Word Error Rate): same calculation at word level

Lower is better. A CER < 0.05 (5%) is considered acceptable for clear
scanned documents. Handwriting is out of scope for this phase.

## Adding new evaluation samples

1. Place the image under `tests/evaluation/samples/`
2. Add an entry to `ground_truth.json` with `filename` and `expected_text`
3. Re-run `eval_ocr.py` to establish the new baseline
