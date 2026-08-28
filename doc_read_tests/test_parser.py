"""
Test for backend.doc_read.parser: DoclingResult / run_docling().

Unlike test_router.py / test_aggregator.py, this one exercises the REAL
docling library (installed in your env), by generating small throwaway
.docx fixtures with python-docx/Pillow and running them through
run_docling(). NOTE: this could not be executed against real docling in
the environment this test was written in (no docling installed there) —
this is the first pass, run it and paste back whatever fails.

Requires: docling, python-docx, Pillow (all present per your `pip list`).

Loads parser.py directly by file path, bypassing backend/doc_read/__init__.py
(which also imports langgraph + the OCR/vision modules — not needed here).
"""

import sys
import tempfile
import shutil
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

import importlib.util  # noqa: E402

_PARSER_PATH = REPO_ROOT / "backend" / "doc_read" / "parser.py"
_spec = importlib.util.spec_from_file_location("parser", _PARSER_PATH)
parser = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(parser)

run_docling = parser.run_docling
DoclingResult = parser.DoclingResult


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


def make_plain_docx(path: Path, paragraphs):
    from docx import Document
    doc = Document()
    for p in paragraphs:
        doc.add_paragraph(p)
    doc.save(str(path))


def make_docx_with_table(path: Path, rows, cols):
    from docx import Document
    doc = Document()
    doc.add_paragraph("Document with a table below.")
    table = doc.add_table(rows=rows, cols=cols)
    for r in range(rows):
        for c in range(cols):
            table.cell(r, c).text = f"r{r}c{c}"
    doc.save(str(path))


def make_docx_with_image(path: Path, img_path: Path):
    from docx import Document
    doc = Document()
    doc.add_paragraph("Document with an embedded image below.")
    doc.add_picture(str(img_path))
    doc.save(str(path))


def make_sample_image(path: Path):
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (200, 100), color="white")
    draw = ImageDraw.Draw(img)
    draw.rectangle([10, 10, 190, 90], outline="black", width=3)
    img.save(str(path))


def main():
    work = Path(tempfile.mkdtemp(prefix="doc_read_parser_test_"))

    # ---- 1. plain text docx, no tables, no images ----
    print("1. run_docling on a plain text .docx (no tables, no images)")
    plain_path = work / "plain_report.docx"
    make_plain_docx(plain_path, [
        "Inspection Summary",
        "This is a routine inspection report for unit 3. "
        "No anomalies were detected during the walkdown.",
        "All readings were within the normal operating range.",
    ])
    try:
        result = run_docling(str(plain_path))
        check("returns a DoclingResult instance", isinstance(result, DoclingResult))
        check("text is non-empty", len(result.text) > 0, repr(result.text[:80]))
        check(
            "extracted text contains our known content",
            "Inspection Summary" in result.text,
            result.text[:200],
        )
        check(
            "extracted text contains body paragraph content",
            "routine inspection report" in result.text,
        )
        check("tables is a list", isinstance(result.tables, list))
        check("no tables detected in a plain-text doc", result.tables == [], result.tables)
        check("has_diagrams is False (no images in doc)", result.has_diagrams is False)
        check(
            "text_density is a float in [0, 1]",
            isinstance(result.text_density, float) and 0.0 <= result.text_density <= 1.0,
            result.text_density,
        )
        check("raw contains num_pages", "num_pages" in result.raw, result.raw)
        check("num_pages is at least 1", result.raw["num_pages"] >= 1, result.raw)
    except Exception as e:
        ERRORS.append(("plain docx", e))
        print(f"  ERROR running run_docling on plain docx: {e!r}")

    # ---- 2. docx with a table ----
    print("\n2. run_docling on a .docx containing a table")
    table_path = work / "table_report.docx"
    make_docx_with_table(table_path, rows=3, cols=2)
    try:
        result = run_docling(str(table_path))
        check("tables list is non-empty", len(result.tables) >= 1, result.tables)
        if result.tables:
            check("each table entry is a dict", isinstance(result.tables[0], dict), result.tables[0])
    except Exception as e:
        ERRORS.append(("docx with table", e))
        print(f"  ERROR running run_docling on table docx: {e!r}")

    # ---- 3. docx with an embedded image ----
    print("\n3. run_docling on a .docx containing an embedded image")
    img_path = work / "sample.png"
    make_sample_image(img_path)
    image_docx_path = work / "image_report.docx"
    make_docx_with_image(image_docx_path, img_path)
    try:
        result = run_docling(str(image_docx_path))
        check(
            "has_diagrams is True when the doc contains an embedded image",
            result.has_diagrams is True,
            result,
        )
    except Exception as e:
        ERRORS.append(("docx with image", e))
        print(f"  ERROR running run_docling on image docx: {e!r}")

    # ---- 4. RuntimeError when DocumentConverter is unavailable ----
    print("\n4. run_docling raises a clear RuntimeError when docling is unavailable")
    original_converter = parser.DocumentConverter
    parser.DocumentConverter = None
    try:
        raised = False
        message = ""
        try:
            run_docling(str(plain_path))
        except RuntimeError as e:
            raised = True
            message = str(e)
        check("raises RuntimeError (not a bare AttributeError/TypeError)", raised)
        check(
            "error message explains docling is not installed",
            "docling is not installed" in message,
            message,
        )
    finally:
        parser.DocumentConverter = original_converter

    # ---- 5. run_docling on a nonexistent file doesn't silently succeed ----
    print("\n5. run_docling on a nonexistent file path raises rather than returning garbage")
    raised_missing = False
    try:
        run_docling(str(work / "does_not_exist.docx"))
    except Exception as e:
        raised_missing = True
        print(f"  (raised {type(e).__name__}: {e})")
    check("raises some exception for a missing file (does not fabricate a result)", raised_missing)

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