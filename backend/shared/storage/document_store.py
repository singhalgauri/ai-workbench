"""
Local, content-addressable storage for original uploads and their processed
outputs (Docling / OCR / VLM results).

Two goals:

1. Dedup — never re-run an expensive extractor on a file that's already
   been processed. Files are keyed by SHA-256, so the same drawing
   re-uploaded, or the same report emailed to two people, gets processed
   once.
2. Durability — human_approval reviewers and later audits need a trail of
   exactly what was read and what was produced from it, independent of the
   in-memory LangGraph state, which disappears once a run finishes.

Filesystem + SQLite only, all under a single local data root. No network
calls — matches the air-gap requirement. Full-disk encryption (LUKS/
dm-crypt) at the OS level is the recommended way to get encryption-at-rest
here rather than encrypting file-by-file in application code, since the
latter would block PaddleOCR/Docling/the VLM from reading files directly.

Directory layout:

    $WORKBENCH_DATA_ROOT/
      documents/
        <sha256>/
          original.<ext>        # content-addressable, one copy per unique file
      tasks/
        <task_id>/
          processed/
            docling.json
            ocr.json
            vision.json
            parsed_content.md
      documents.db               # SQLite metadata + audit linkage
"""

import hashlib
import json
import os
import shutil
import sqlite3
import time
from pathlib import Path
from typing import Optional, Dict, Any, List

DATA_ROOT = Path(os.environ.get("WORKBENCH_DATA_ROOT", "/data/workbench"))
DOCS_ROOT = DATA_ROOT / "documents"
TASKS_ROOT = DATA_ROOT / "tasks"
DB_PATH = DATA_ROOT / "documents.db"


def _sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _init_db(conn: sqlite3.Connection) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS files (
            sha256 TEXT PRIMARY KEY,
            original_filename TEXT,
            stored_path TEXT,
            category TEXT,
            first_seen REAL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS task_documents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            task_id TEXT,
            sha256 TEXT,
            role TEXT,               -- 'docling' | 'ocr' | 'vision' | 'parsed_content'
            extractor_used TEXT,
            source_confidence REAL,
            stored_path TEXT,
            audit_hash TEXT,
            created_at REAL
        )
    """)
    conn.commit()


class DocumentStore:
    def __init__(self):
        DOCS_ROOT.mkdir(parents=True, exist_ok=True)
        TASKS_ROOT.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        _init_db(self._conn)

    # ---------- originals: content-addressable, deduped ----------

    def store_original(self, file_path: str, category: Optional[str] = None) -> Dict[str, Any]:
        """
        Copies the original file into the content-addressable store keyed by
        SHA-256. If this exact file was already ingested (byte-identical),
        returns the existing record instead of storing a duplicate.
        """
        sha = _sha256_file(file_path)
        row = self._conn.execute(
            "SELECT stored_path, category FROM files WHERE sha256 = ?", (sha,)
        ).fetchone()

        if row:
            return {"sha256": sha, "stored_path": row[0], "category": row[1], "deduped": True}

        ext = Path(file_path).suffix
        dest_dir = DOCS_ROOT / sha
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest_path = dest_dir / f"original{ext}"
        shutil.copy2(file_path, dest_path)

        self._conn.execute(
            "INSERT INTO files (sha256, original_filename, stored_path, category, first_seen) "
            "VALUES (?, ?, ?, ?, ?)",
            (sha, Path(file_path).name, str(dest_path), category, time.time()),
        )
        self._conn.commit()

        return {"sha256": sha, "stored_path": str(dest_path), "category": category, "deduped": False}

    def get_cached_extraction(self, sha256: str, role: str) -> Optional[str]:
        """
        Returns the stored path of a previous extraction (role='docling',
        'ocr', 'vision') for this exact file if one exists — regardless of
        which task_id produced it. Lets classify_node/docling_node/ocr_node
        skip re-running a model on a file that's already been processed
        under a different task.
        """
        row = self._conn.execute(
            "SELECT stored_path FROM task_documents "
            "WHERE sha256 = ? AND role = ? ORDER BY created_at DESC LIMIT 1",
            (sha256, role),
        ).fetchone()
        return row[0] if row else None

    # ---------- per-task processed outputs ----------

    def store_task_output(
        self,
        task_id: str,
        sha256: str,
        role: str,
        content: Any,
        extractor_used: Optional[str] = None,
        source_confidence: Optional[float] = None,
        audit_hash: Optional[str] = None,
    ) -> str:
        """
        Persists one processed-output artifact (docling probe json, ocr
        json, vision json, or the final parsed_content markdown) under the
        task's own directory, and records it in the metadata DB — both for
        later retrieval by task_id, and for cache reuse by sha256.
        """
        task_dir = TASKS_ROOT / task_id / "processed"
        task_dir.mkdir(parents=True, exist_ok=True)

        is_text = isinstance(content, str)
        dest_path = task_dir / (f"{role}.md" if is_text else f"{role}.json")
        dest_path.write_text(content if is_text else json.dumps(content, indent=2, default=str))

        self._conn.execute(
            "INSERT INTO task_documents "
            "(task_id, sha256, role, extractor_used, source_confidence, stored_path, audit_hash, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (task_id, sha256, role, extractor_used, source_confidence, str(dest_path), audit_hash, time.time()),
        )
        self._conn.commit()
        return str(dest_path)

    def get_task_manifest(self, task_id: str) -> List[Dict[str, Any]]:
        """Everything stored for a given task, in order — useful for the human_approval review screen."""
        rows = self._conn.execute(
            "SELECT role, extractor_used, source_confidence, stored_path, audit_hash, created_at "
            "FROM task_documents WHERE task_id = ? ORDER BY created_at",
            (task_id,),
        ).fetchall()
        cols = ["role", "extractor_used", "source_confidence", "stored_path", "audit_hash", "created_at"]
        return [dict(zip(cols, r)) for r in rows]

    # ---------- retention ----------

    def purge_older_than(self, days: int) -> int:
        """
        Deletes task-scoped processed outputs older than `days`. Originals in
        the content-addressable store are left alone here, since more than
        one task may reference the same sha256 — purge those separately
        (e.g. purge_unreferenced_originals) if policy requires it.
        """
        cutoff = time.time() - days * 86400
        rows = self._conn.execute(
            "SELECT id, stored_path FROM task_documents WHERE created_at < ?", (cutoff,)
        ).fetchall()
        for _id, path in rows:
            Path(path).unlink(missing_ok=True)
        self._conn.execute("DELETE FROM task_documents WHERE created_at < ?", (cutoff,))
        self._conn.commit()
        return len(rows)


_store: Optional[DocumentStore] = None


def get_store() -> DocumentStore:
    global _store
    if _store is None:
        _store = DocumentStore()
    return _store
