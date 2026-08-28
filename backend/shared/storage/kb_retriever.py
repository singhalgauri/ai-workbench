"""
kb_retriever.py  —  Knowledge-Base Retrieval
=============================================
Given a user query, embeds it with Ollama, searches the Qdrant collection,
and returns the top-k most relevant text chunks with their source metadata.

Usage
-----
    from kb_retriever import search_kb, KBSearchResult

    results = await search_kb("what are the inspection steps for valve X?", top_k=5)
    for r in results:
        print(r.score, r.source, r.text[:120])
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import List, Optional

import httpx

QDRANT_URL = os.environ.get("QDRANT_URL", "http://localhost:6333")
QDRANT_PATH = os.environ.get("QDRANT_PATH", "")
QDRANT_COLLECTION = os.environ.get("QDRANT_COLLECTION", "workbench_kb")
EMBEDDING_MODEL = os.environ.get("EMBEDDING_MODEL", "nomic-embed-text")
OLLAMA_URL = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434")
SCORE_THRESHOLD = float(os.environ.get("KB_SCORE_THRESHOLD", "0.35"))


# ── Qdrant (lazy, shared singleton from kb_indexer if imported first) ─────────

_qdrant = None


def _get_qdrant():
    global _qdrant
    if _qdrant is not None:
        return _qdrant
    from qdrant_client import QdrantClient
    if QDRANT_PATH:
        _qdrant = QdrantClient(path=QDRANT_PATH)
    else:
        _qdrant = QdrantClient(url=QDRANT_URL)
    return _qdrant


# ── Query embedding ────────────────────────────────────────────────────────────

async def _embed_query(text: str) -> List[float]:
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.post(
            f"{OLLAMA_URL}/api/embeddings",
            json={"model": EMBEDDING_MODEL, "prompt": text},
        )
        response.raise_for_status()
        return response.json()["embedding"]


# ── Result type ────────────────────────────────────────────────────────────────

@dataclass
class KBSearchResult:
    text: str
    source: str
    score: float
    chunk_index: int
    file_path: str = ""
    sha256: str = ""


# ── Public API ─────────────────────────────────────────────────────────────────

async def search_kb(
    query: str,
    top_k: int = 5,
    score_threshold: Optional[float] = None,
) -> List[KBSearchResult]:
    """
    Embed `query`, search Qdrant, and return up to `top_k` chunks above
    `score_threshold` similarity.  Returns [] on any error (Qdrant offline,
    collection empty, embedding model not available) — callers degrade to
    answering without context.
    """
    threshold = score_threshold if score_threshold is not None else SCORE_THRESHOLD

    try:
        vector = await _embed_query(query)
    except Exception as exc:
        print(f"[KB Retriever] Embedding failed: {exc} — returning no context")
        return []

    try:
        client = _get_qdrant()
        hits = client.search(
            collection_name=QDRANT_COLLECTION,
            query_vector=vector,
            limit=top_k,
            score_threshold=threshold,
        )
    except Exception as exc:
        print(f"[KB Retriever] Qdrant search failed: {exc} — returning no context")
        return []

    results: List[KBSearchResult] = []
    for hit in hits:
        payload = hit.payload or {}
        results.append(
            KBSearchResult(
                text=payload.get("text", ""),
                source=payload.get("source", "unknown"),
                score=hit.score,
                chunk_index=payload.get("chunk_index", 0),
                file_path=payload.get("file_path", ""),
                sha256=payload.get("sha256", ""),
            )
        )

    print(f"[KB Retriever] Query='{query[:60]}' → {len(results)} hits (threshold={threshold})")
    return results


def has_indexed_documents() -> bool:
    """Quick check: are there any vectors in the Qdrant collection?"""
    try:
        client = _get_qdrant()
        info = client.get_collection(QDRANT_COLLECTION)
        return (info.points_count or 0) > 0
    except Exception:
        return False


def get_kb_stats() -> dict:
    """Return basic stats for the /system/status endpoint."""
    try:
        client = _get_qdrant()
        info = client.get_collection(QDRANT_COLLECTION)
        return {
            "collection": QDRANT_COLLECTION,
            "vectors": info.points_count or 0,
            "status": str(info.status),
        }
    except Exception as exc:
        return {"collection": QDRANT_COLLECTION, "vectors": 0, "status": f"unavailable: {exc}"}
