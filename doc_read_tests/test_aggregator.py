"""
Smoke test for backend.doc_read.aggregator.aggregate().

Pure logic, no I/O — uses types.SimpleNamespace stand-ins for
DoclingResult / OCRResult / VisionResult instead of the real dataclasses,
so this has zero dependency on docling/paddleocr/the VLM client actually
being installed. Loads aggregator.py directly by file path, bypassing
backend/doc_read/__init__.py (which pulls in langgraph + the extractors).
"""

import sys
from types import SimpleNamespace
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

import importlib.util  # noqa: E402

_AGG_PATH = REPO_ROOT / "backend" / "doc_read" / "aggregator.py"
_spec = importlib.util.spec_from_file_location("aggregator", _AGG_PATH)
aggregator = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(aggregator)

aggregate = aggregator.aggregate


PASS = []
FAIL = []


def check(name: str, condition: bool, detail: str = ""):
    if condition:
        PASS.append(name)
        print(f"  PASS  {name}")
    else:
        FAIL.append(name)
        print(f"  FAIL  {name}  {detail}")


def main():
    # ---- 1. nothing at all ----
    print("1. aggregate() with no sources")
    result = aggregate()
    check("empty parsed_content", result["parsed_content"] == "", repr(result["parsed_content"]))
    check(
        "all used_* flags False",
        result["parsed_metadata"] == {"used_docling": False, "used_ocr": False, "used_vision": False},
        result["parsed_metadata"],
    )
    check("confidence is 0.0 with no signals", result["source_confidence"] == 0.0)

    # ---- 2. docling only, no tables ----
    print("\n2. docling only, no tables")
    docling = SimpleNamespace(text="Section 1 body text.", tables=[])
    result = aggregate(docling_result=docling)
    expected = "## Extracted Document Text\nSection 1 body text."
    check("parsed_content is just the text section", result["parsed_content"] == expected, result["parsed_content"])
    check("no tables section when tables list is empty (falsy)", "## Tables" not in result["parsed_content"])
    check("used_docling True, others False", result["parsed_metadata"]["used_docling"] is True)
    check("confidence is exactly 1.0 for docling alone", result["source_confidence"] == 1.0)

    # ---- 3. docling with tables ----
    print("\n3. docling with tables")
    docling = SimpleNamespace(text="Body.", tables=[{"rows": 3}, {"rows": 5}])
    result = aggregate(docling_result=docling)
    check(
        "tables section present with correct count",
        "## Tables (2 found)" in result["parsed_content"],
        result["parsed_content"],
    )

    # ---- 4. ocr only ----
    print("\n4. ocr only")
    ocr = SimpleNamespace(text="Noisy scanned text.", mean_confidence=0.62)
    result = aggregate(ocr_result=ocr)
    expected = "## OCR Extracted Text\nNoisy scanned text."
    check("parsed_content is just the OCR section", result["parsed_content"] == expected, result["parsed_content"])
    check("used_ocr True, others False", result["parsed_metadata"] == {
        "used_docling": False, "used_ocr": True, "used_vision": False,
    })
    check(
        "confidence equals ocr.mean_confidence exactly (single signal)",
        result["source_confidence"] == 0.62,
        result["source_confidence"],
    )

    # ---- 5. vision only, no extracted fields ----
    print("\n5. vision only, no extracted fields")
    vision = SimpleNamespace(description="A centrifugal pump with a corroded flange.", extracted_fields={})
    result = aggregate(vision_result=vision)
    expected = "## Visual / Diagram Interpretation\nA centrifugal pump with a corroded flange."
    check("parsed_content is just the description section", result["parsed_content"] == expected, result["parsed_content"])
    check("no fields section when extracted_fields is empty (falsy)", "## Extracted Fields" not in result["parsed_content"])
    check("confidence is exactly 0.75 for vision alone", result["source_confidence"] == 0.75)

    # ---- 6. vision with extracted fields ----
    print("\n6. vision with extracted fields")
    vision = SimpleNamespace(
        description="Nameplate photo.",
        extracted_fields={"model": "XJ-200", "serial": "SN-88213"},
    )
    result = aggregate(vision_result=vision)
    check("fields section header present", "## Extracted Fields" in result["parsed_content"])
    check("model field formatted as bullet", "- model: XJ-200" in result["parsed_content"])
    check("serial field formatted as bullet", "- serial: SN-88213" in result["parsed_content"])
    # dict insertion order is preserved in Python 3.7+, so 'model' must come before 'serial'
    check(
        "field order follows dict insertion order",
        result["parsed_content"].index("model") < result["parsed_content"].index("serial"),
    )

    # ---- 7. all three combined ----
    print("\n7. all three sources combined")
    docling = SimpleNamespace(text="Digital text body.", tables=[])
    ocr = SimpleNamespace(text="OCR text body.", mean_confidence=0.80)
    vision = SimpleNamespace(description="Diagram summary.", extracted_fields={"tag": "V-101"})
    result = aggregate(docling_result=docling, ocr_result=ocr, vision_result=vision)

    check(
        "sections appear in docling -> ocr -> vision order",
        (
            result["parsed_content"].index("Extracted Document Text")
            < result["parsed_content"].index("OCR Extracted Text")
            < result["parsed_content"].index("Visual / Diagram Interpretation")
        ),
    )
    check(
        "sections are joined with a blank line (double newline)",
        "\n\n" in result["parsed_content"],
    )
    check(
        "all used_* flags True",
        result["parsed_metadata"] == {"used_docling": True, "used_ocr": True, "used_vision": True},
        result["parsed_metadata"],
    )
    # (1.0 + 0.80 + 0.75) / 3 = 0.85
    check(
        "confidence is the mean of all three signals, rounded to 3dp",
        result["source_confidence"] == 0.85,
        result["source_confidence"],
    )

    # ---- 8. rounding precision ----
    print("\n8. confidence rounding to 3 decimal places")
    ocr = SimpleNamespace(text="x", mean_confidence=0.333333)
    docling = SimpleNamespace(text="y", tables=[])
    result = aggregate(docling_result=docling, ocr_result=ocr)
    # (1.0 + 0.333333) / 2 = 0.6666665 -> rounds to 0.667
    check(
        "result is rounded to exactly 3 decimal places",
        result["source_confidence"] == 0.667,
        result["source_confidence"],
    )

    # ---- summary ----
    print(f"\n{'='*50}")
    print(f"{len(PASS)} passed, {len(FAIL)} failed")
    if FAIL:
        print("Failed checks:")
        for name in FAIL:
            print(f"  - {name}")

    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())