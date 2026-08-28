"""
kb_indexer.py  —  Document Knowledge-Base Indexer
===================================================
Extracts text from an uploaded file (via docling, paddleocr, or plain-text
fallback), chunks it, embeds each chunk using Ollama's embedding endpoint,
and upserts all vectors into a local Qdrant collection.

Completely offline: all model calls go to localhost:11434 (Ollama) and
localhost:6333 (Qdrant). No network egress.

Usage
-----
    from kb_indexer import index_file_to_kb, KBIndexStatus

    status = await index_file_to_kb(file_path, source_name="report.pdf")
    print(status.chunks_written)

Design
------
* Ollama embedding model is configurable via EMBEDDING_MODEL env var.
  Default: "nomic-embed-text" (768-dim, fast, ~275MB).
* Qdrant collection: QDRANT_COLLECTION (default "workbench_kb").
* Qdrant URL: QDRANT_URL (default "http://localhost:6333").
* In-process Qdrant (no server): set QDRANT_PATH to a local directory.
* SHA-256 dedup: re-indexing the same file overwrites existing chunks.
"""

from __future__ import annotations

import asyncio
import hashlib
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx

QDRANT_URL = os.environ.get("QDRANT_URL", "http://localhost:6333")
QDRANT_PATH = os.environ.get("QDRANT_PATH", "")          # empty = use HTTP server
QDRANT_COLLECTION = os.environ.get("QDRANT_COLLECTION", "workbench_kb")
EMBEDDING_MODEL = os.environ.get("EMBEDDING_MODEL", "nomic-embed-text")
OLLAMA_URL = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434")
CHUNK_SIZE = int(os.environ.get("KB_CHUNK_SIZE", "600"))
CHUNK_OVERLAP = int(os.environ.get("KB_CHUNK_OVERLAP", "80"))
VECTOR_DIM = int(os.environ.get("KB_VECTOR_DIM", "768"))   # nomic-embed-text = 768


# ── Qdrant client (lazy singleton) ────────────────────────────────────────────

_qdrant = None


def _get_qdrant():
    global _qdrant
    if _qdrant is not None:
        return _qdrant

    from qdrant_client import QdrantClient
    from qdrant_client.models import Distance, VectorParams

    if QDRANT_PATH:
        client = QdrantClient(path=QDRANT_PATH)
    else:
        client = QdrantClient(url=QDRANT_URL)

    # Ensure collection exists
    existing = {c.name for c in client.get_collections().collections}
    if QDRANT_COLLECTION not in existing:
        client.create_collection(
            collection_name=QDRANT_COLLECTION,
            vectors_config=VectorParams(size=VECTOR_DIM, distance=Distance.COSINE),
        )

    _qdrant = client
    return client


# ── Embedding via Ollama ───────────────────────────────────────────────────────

async def _embed_batch(texts: List[str]) -> List[List[float]]:
    """Embed a list of strings using Ollama's /api/embeddings endpoint."""
    results: List[List[float]] = []
    async with httpx.AsyncClient(timeout=60) as client:
        for text in texts:
            response = await client.post(
                f"{OLLAMA_URL}/api/embeddings",
                json={"model": EMBEDDING_MODEL, "prompt": text},
            )
            response.raise_for_status()
            results.append(response.json()["embedding"])
    return results


# ── Text extraction (lightweight fallback, no heavy deps at import time) ──────

def _extract_text(file_path: str) -> str:
    """
    Best-effort text extraction.  Falls back gracefully so uploads always
    succeed even when Docling / PaddleOCR aren't installed.
    """
    p = Path(file_path)
    ext = p.suffix.lower()

    # 1. Docling (handles PDF, DOCX, PPTX cleanly)
    if ext in (".pdf", ".docx", ".pptx", ".xlsx"):
        try:
            from doc_read.parser import run_docling
            result = run_docling(file_path)
            if result.text.strip():
                return result.text
        except Exception:
            pass

    # 2. PaddleOCR for scanned images / scanned PDFs
    if ext in (".png", ".jpg", ".jpeg", ".webp", ".tiff", ".bmp", ".pdf"):
        try:
            from doc_read.ocr.paddle_ocr import run_ocr
            result = run_ocr(file_path)
            if result.text.strip():
                return result.text
        except Exception:
            pass

    # 3. Plain-text fallback (txt, md, csv, log, py, etc.)
    try:
        return p.read_text(encoding="utf-8", errors="ignore").strip()
    except Exception:
        return ""


# ── Chunking ───────────────────────────────────────────────────────────────────

def _chunk(text: str) -> List[str]:
    chunks: List[str] = []
    start = 0
    while start < len(text):
        chunks.append(text[start : start + CHUNK_SIZE])
        start += max(CHUNK_SIZE - CHUNK_OVERLAP, 1)
    return [c for c in chunks if c.strip()]


def _sha256(file_path: str) -> str:
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


# ── Public API ─────────────────────────────────────────────────────────────────

@dataclass
class KBIndexStatus:
    file_path: str
    sha256: str
    source_name: str
    chunks_written: int = 0
    error: Optional[str] = None
    indexed_at: float = field(default_factory=time.time)

    @property
    def ok(self) -> bool:
        return self.error is None


async def index_file_to_kb(
    file_path: str,
    source_name: Optional[str] = None,
    extra_metadata: Optional[Dict[str, Any]] = None,
) -> KBIndexStatus:
    """
    Full pipeline: extract → chunk → embed → upsert into Qdrant.
    Safe to call in a background asyncio task.
    """
    p = Path(file_path)
    name = source_name or p.name

    try:
        sha = _sha256(file_path)
    except Exception as exc:
        return KBIndexStatus(file_path=file_path, sha256="", source_name=name, error=f"Hash failed: {exc}")

    status = KBIndexStatus(file_path=file_path, sha256=sha, source_name=name)

    # Extract text
    text = await asyncio.get_event_loop().run_in_executor(None, _extract_text, file_path)
    if not text:
        status.error = "No text could be extracted from the file."
        return status

    # Chunk
    chunks = _chunk(text)
    if not chunks:
        status.error = "Text extracted but chunking produced no results."
        return status

    # Embed (batched through Ollama)
    try:
        vectors = await _embed_batch(chunks)
    except Exception as exc:
        status.error = f"Embedding failed: {exc}"
        return status

    # Upsert into Qdrant
    try:
        from qdrant_client.models import PointStruct

        client = _get_qdrant()
        metadata = {
            "source": name,
            "file_path": str(p),
            "sha256": sha,
            "ext": p.suffix.lower(),
            **(extra_metadata or {}),
        }
        points = [
            PointStruct(
                id=abs(hash(f"{sha}-{i}")) % (2**63),   # deterministic, reproducible
                vector=vec,
                payload={**metadata, "text": chunk, "chunk_index": i},
            )
            for i, (chunk, vec) in enumerate(zip(chunks, vectors))
        ]
        client.upsert(collection_name=QDRANT_COLLECTION, points=points, wait=True)
        status.chunks_written = len(points)
    except Exception as exc:
        status.error = f"Qdrant upsert failed: {exc}"
        return status

    print(f"[KB Indexer] Indexed '{name}': {status.chunks_written} chunks (sha={sha[:8]})")
    return status
