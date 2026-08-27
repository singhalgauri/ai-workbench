"""
Smoke test for backend.doc_read.router: classify_by_path() and
refine_pdf_classification().

Pure logic, no I/O — no Docling/PaddleOCR/LangGraph/DB involved, so this
runs instantly and has no dependency surface beyond the router module
itself. Deliberately does NOT import backend.doc_read (the package
__init__), since that pulls in langgraph/docling/paddleocr and the
still-missing audit_log/model_router — this loads router.py directly by
file path instead.
"""

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

import importlib.util  # noqa: E402

_ROUTER_PATH = REPO_ROOT / "backend" / "doc_read" / "router.py"
_spec = importlib.util.spec_from_file_location("router", _ROUTER_PATH)
router = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(router)

classify_by_path = router.classify_by_path
refine_pdf_classification = router.refine_pdf_classification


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
    # ---- classify_by_path: digital text extensions ----
    print("1. classify_by_path — digital text extensions")
    for ext in ["docx", "doc", "pptx", "ppt", "xlsx", "xls", "txt", "md", "rtf", "csv"]:
        got = classify_by_path(f"report.{ext}")
        check(f".{ext} -> digital_text", got == "digital_text", got)
    check(
        "extension match is case-insensitive",
        classify_by_path("Report.DOCX") == "digital_text",
    )

    # ---- classify_by_path: PDFs always deferred ----
    print("\n2. classify_by_path — PDFs")
    check(
        "plain.pdf -> pdf_unknown (deferred to refine step)",
        classify_by_path("inspection_report.pdf") == "pdf_unknown",
    )
    check(
        "even a drawing-named PDF -> pdf_unknown (hint only applies to images here)",
        classify_by_path("P&ID-4471-Rev2.pdf") == "pdf_unknown",
    )

    # ---- classify_by_path: images without drawing hint ----
    print("\n3. classify_by_path — plain scanned images")
    for ext in ["png", "jpg", "jpeg", "tif", "tiff", "bmp", "webp"]:
        got = classify_by_path(f"scan_page1.{ext}")
        check(f"scan_page1.{ext} -> scanned", got == "scanned", got)

    # ---- classify_by_path: images WITH drawing hint ----
    print("\n4. classify_by_path — drawing-hinted images -> visual")
    drawing_names = [
        "P&ID-4471-Rev2.png",
        "PID_unit3.jpg",
        "pump_house_ISO_DWG.png",
        "GAD_pump_house.png",
        "site_layout.jpeg",
        "compressor_schematic.png",
        "motor_nameplate.jpg",
        "valve_elevation_view.png",
        "datasheet_drg_A1.png",
    ]
    for name in drawing_names:
        got = classify_by_path(name)
        check(f"{name} -> visual", got == "visual", got)

    check(
        "hint match is case-insensitive",
        classify_by_path("PUMP_SCHEMATIC.PNG") == "visual",
    )
    check(
        "a filename merely containing 'layout' still counts (broad hint)",
        classify_by_path("warehouse_layout_v3.png") == "visual",
    )

    # ---- classify_by_path: unknown / unrecognized ----
    print("\n5. classify_by_path — unrecognized extensions never raise")
    for name in ["archive.zip", "notes.xyz", "no_extension_at_all", "video.mp4"]:
        got = classify_by_path(name)
        check(f"{name} -> unknown (no exception)", got == "unknown", got)

    # ---- refine_pdf_classification: core branches ----
    print("\n6. refine_pdf_classification — core branches")
    check(
        "diagrams + low density -> visual",
        refine_pdf_classification(text_density=0.02, has_diagrams=True) == "visual",
    )
    check(
        "diagrams + mid density -> mixed",
        refine_pdf_classification(text_density=0.30, has_diagrams=True) == "mixed",
    )
    check(
        "no diagrams + very low density -> scanned",
        refine_pdf_classification(text_density=0.01, has_diagrams=False) == "scanned",
    )
    check(
        "no diagrams + normal density -> digital_text",
        refine_pdf_classification(text_density=0.80, has_diagrams=False) == "digital_text",
    )

    # ---- refine_pdf_classification: threshold boundaries ----
    print("\n7. refine_pdf_classification — boundary values")
    check(
        "diagrams present, density exactly 0.05 -> visual (0.05 < 0.15 wins)",
        refine_pdf_classification(text_density=0.05, has_diagrams=True) == "visual",
    )
    check(
        "diagrams present, density exactly 0.15 -> mixed (not < 0.15, exclusive bound)",
        refine_pdf_classification(text_density=0.15, has_diagrams=True) == "mixed",
    )
    check(
        "diagrams present, density just under 0.15 -> visual",
        refine_pdf_classification(text_density=0.1499, has_diagrams=True) == "visual",
    )
    check(
        "no diagrams, density exactly 0.05 -> digital_text (not < 0.05, exclusive bound)",
        refine_pdf_classification(text_density=0.05, has_diagrams=False) == "digital_text",
    )
    check(
        "no diagrams, density just under 0.05 -> scanned",
        refine_pdf_classification(text_density=0.0499, has_diagrams=False) == "scanned",
    )
    check(
        "no diagrams, density 0.0 -> scanned",
        refine_pdf_classification(text_density=0.0, has_diagrams=False) == "scanned",
    )
    check(
        "diagrams present, density 0.0 -> visual (still under 0.15)",
        refine_pdf_classification(text_density=0.0, has_diagrams=True) == "visual",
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