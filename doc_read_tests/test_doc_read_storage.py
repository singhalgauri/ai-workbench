"""
Smoke test for backend.shared.storage.document_store.DocumentStore.

Verifies, against a real (throwaway) filesystem + SQLite DB, that:
  1. store_original() actually copies a file into the content-addressable
     store and dedupes byte-identical re-uploads.
  2. store_task_output() actually writes the processed JSON/markdown files
     to disk under tasks/<task_id>/processed/, not just to the DB.
  3. get_cached_extraction() finds a prior extraction by sha256 + role.
  4. get_task_manifest() returns everything written for a task, in order.
  5. purge_older_than() removes old task outputs without touching the
     content-addressable originals.

This does NOT touch Docling / PaddleOCR / the VLM / LangGraph / Chroma —
none of those are needed to prove the storage layer itself is correct.
Run this on its own; the full graph needs those extra deps installed
separately.

Uses a temp WORKBENCH_DATA_ROOT so nothing here touches your real
/data/workbench, and cleans up after itself.
"""

import json
import os
import sys
import tempfile
import shutil
import time
from pathlib import Path

# Make `backend` importable when this file is run directly
# (python tests\test_doc_read_storage.py from the repo root).
REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

# Point the storage module at a fresh temp dir BEFORE importing it, since
# DATA_ROOT is read from the environment at import time.
_TMP_ROOT = Path(tempfile.mkdtemp(prefix="doc_read_storage_test_"))
os.environ["WORKBENCH_DATA_ROOT"] = str(_TMP_ROOT)

# Load document_store.py directly by file path rather than via
# `from backend.shared.storage.document_store import DocumentStore`.
# The storage *package*'s __init__.py eagerly imports rag_indexer, which
# needs chromadb + sentence-transformers — heavy deps this storage-only
# test has no reason to require. Going straight at the file sidesteps
# backend/shared/storage/__init__.py entirely. If you've since made that
# __init__.py lazy, you can switch back to a normal import.
import importlib.util  # noqa: E402

_DOC_STORE_PATH = REPO_ROOT / "backend" / "shared" / "storage" / "document_store.py"
_spec = importlib.util.spec_from_file_location("document_store", _DOC_STORE_PATH)
_document_store = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_document_store)
DocumentStore = _document_store.DocumentStore


PASS = []
FAIL = []


def check(name: str, condition: bool, detail: str = ""):
    if condition:
        PASS.append(name)
        print(f"  PASS  {name}")
    else:
        FAIL.append(name)
        print(f"  FAIL  {name}  {detail}")


def make_sample_file(dir_: Path, name: str, content: str) -> str:
    p = dir_ / name
    p.write_text(content)
    return str(p)


def main():
    print(f"Using temp WORKBENCH_DATA_ROOT: {_TMP_ROOT}\n")

    work = Path(tempfile.mkdtemp(prefix="doc_read_storage_src_"))
    store = DocumentStore()

    # ---- 1. store_original: fresh file gets copied + registered ----
    print("1. store_original (new file)")
    file_a = make_sample_file(work, "report_a.txt", "Inspection report A, page 1 of 3.")
    result_a = store.store_original(file_a, category="digital_text")

    check("returns a sha256", len(result_a["sha256"]) == 64)
    check("not marked as deduped on first ingest", result_a["deduped"] is False)
    check(
        "original actually copied to disk",
        Path(result_a["stored_path"]).exists(),
        result_a["stored_path"],
    )
    check(
        "copied content matches source",
        Path(result_a["stored_path"]).read_text() == Path(file_a).read_text(),
    )

    # ---- 2. store_original: byte-identical re-upload dedupes ----
    print("\n2. store_original (duplicate content, different filename)")
    file_a_dup = make_sample_file(work, "report_a_copy.txt", "Inspection report A, page 1 of 3.")
    result_a_dup = store.store_original(file_a_dup)

    check("dedup flag set on identical re-upload", result_a_dup["deduped"] is True)
    check("dedup returns the same sha256", result_a_dup["sha256"] == result_a["sha256"])
    check(
        "dedup does not create a second copy",
        len(list((Path(_TMP_ROOT) / "documents" / result_a["sha256"]).iterdir())) == 1,
    )

    # ---- 3. a different file gets its own sha256 ----
    print("\n3. store_original (genuinely different file)")
    file_b = make_sample_file(work, "drawing_b.txt", "P&ID-4471-Rev2 placeholder content.")
    result_b = store.store_original(file_b, category="visual")
    check("different content -> different sha256", result_b["sha256"] != result_a["sha256"])

    # ---- 4. store_task_output: JSON output actually written to disk ----
    print("\n4. store_task_output (dict payload -> .json file)")
    task_id = "task-0001"
    docling_path = store.store_task_output(
        task_id, result_a["sha256"], "docling",
        {"text": "extracted text", "text_density": 0.42, "has_diagrams": False},
        extractor_used="docling",
    )
    check("docling output file exists", Path(docling_path).exists(), docling_path)
    check("docling output path ends in .json", docling_path.endswith("docling.json"))
    written = json.loads(Path(docling_path).read_text())
    check("docling json round-trips correctly", written["text_density"] == 0.42)

    # ---- 5. store_task_output: text payload -> .md file ----
    print("\n5. store_task_output (string payload -> .md file)")
    parsed_path = store.store_task_output(
        task_id, result_a["sha256"], "parsed_content",
        "# Report A\n\nFull merged markdown content here.",
        source_confidence=0.91,
    )
    check("parsed_content output file exists", Path(parsed_path).exists(), parsed_path)
    check("parsed_content path ends in .md", parsed_path.endswith("parsed_content.md"))
    check(
        "markdown content written verbatim",
        Path(parsed_path).read_text().startswith("# Report A"),
    )

    # ---- 6. get_cached_extraction: finds it back by sha256 + role ----
    print("\n6. get_cached_extraction")
    cached = store.get_cached_extraction(result_a["sha256"], role="docling")
    check("cache lookup finds the docling output", cached == docling_path)
    missing = store.get_cached_extraction(result_b["sha256"], role="docling")
    check("cache lookup returns None for a file never processed", missing is None)

    # ---- 7. get_task_manifest: everything for this task, in order ----
    print("\n7. get_task_manifest")
    manifest = store.get_task_manifest(task_id)
    roles = [row["role"] for row in manifest]
    check("manifest has both entries", roles == ["docling", "parsed_content"])
    check(
        "manifest preserves extractor/confidence fields",
        manifest[0]["extractor_used"] == "docling" and manifest[1]["source_confidence"] == 0.91,
    )

    # ---- 8. purge_older_than: removes old task outputs, keeps originals ----
    print("\n8. purge_older_than")
    # Backdate the two rows we just wrote so they look 10 days old.
    old_time = time.time() - 10 * 86400
    store._conn.execute(
        "UPDATE task_documents SET created_at = ? WHERE task_id = ?", (old_time, task_id)
    )
    store._conn.commit()

    purged_count = store.purge_older_than(days=5)
    check("purge reports 2 rows removed", purged_count == 2, purged_count)
    check("docling.json actually deleted from disk", not Path(docling_path).exists())
    check("parsed_content.md actually deleted from disk", not Path(parsed_path).exists())
    check(
        "original file A is untouched by purge",
        Path(result_a["stored_path"]).exists(),
    )
    check(
        "manifest is empty for the purged task",
        store.get_task_manifest(task_id) == [],
    )

    # ---- summary ----
    print(f"\n{'='*50}")
    print(f"{len(PASS)} passed, {len(FAIL)} failed")
    if FAIL:
        print("Failed checks:")
        for name in FAIL:
            print(f"  - {name}")

    # cleanup
    shutil.rmtree(_TMP_ROOT, ignore_errors=True)
    shutil.rmtree(work, ignore_errors=True)

    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())