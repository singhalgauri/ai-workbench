"""
Pushes doc_read's aggregated output into the local Chroma collection so
future `rag` node queries can retrieve it. This is opt-in per task (see
`should_index` in doc_read/graph.py) — a one-off scanned inspection report
you're drafting a single approval note from doesn't necessarily need to
join the permanent knowledge base; an SOP or manual you want the org to be
able to query repeatedly does.

Chunking here is intentionally simple (fixed-size with overlap). If
citation quality against section boundaries matters later, swap this for a
chunker that walks Docling's structural output (headings/paragraphs)
instead of raw character offsets.

Runs entirely locally: Chroma is a persistent on-disk client, and the
sentence-transformers embedding model is loaded from the offline model
bundle — no network calls.
"""

from typing import Dict, Any, List
import os

try:
    import chromadb
except ImportError:
    chromadb = None

try:
    from sentence_transformers import SentenceTransformer
except ImportError:
    SentenceTransformer = None

CHROMA_PATH = os.environ.get("WORKBENCH_CHROMA_PATH", "/data/workbench/chroma")
COLLECTION_NAME = "org_knowledge_base"
EMBEDDING_MODEL = "all-MiniLM-L6-v2"  # local weights, part of the offline bundle

_client = None
_embedder = None


def _get_client():
    global _client
    if _client is None:
        if chromadb is None:
            raise RuntimeError(
                "chromadb is not installed in this environment. "
                "Install it as part of the offline model bundle."
            )
        _client = chromadb.PersistentClient(path=CHROMA_PATH)
    return _client


def _get_embedder():
    global _embedder
    if _embedder is None:
        if SentenceTransformer is None:
            raise RuntimeError(
                "sentence-transformers is not installed in this environment. "
                "Install it as part of the offline model bundle."
            )
        _embedder = SentenceTransformer(EMBEDDING_MODEL)
    return _embeddert



def _chunk(text: str, size: int = 800, overlap: int = 100) -> List[str]:
    chunks = []
    start = 0
    while start < len(text):
        chunks.append(text[start:start + size])
        start += max(size - overlap, 1)
    return chunks


def index_document(task_id: str, sha256: str, parsed_content: str, metadata: Dict[str, Any]) -> int:
    """
    Chunks + embeds parsed_content and upserts into Chroma, keyed so a
    re-index of the same file (same sha256) overwrites rather than
    duplicates. Returns the number of chunks written.
    """
    if not parsed_content.strip():
        return 0

    collection = _get_client().get_or_create_collection(COLLECTION_NAME)
    embedder = _get_embedder()

    chunks = _chunk(parsed_content)
    embeddings = embedder.encode(chunks).tolist()
    ids = [f"{sha256}-{i}" for i in range(len(chunks))]
    metadatas = [
        {**metadata, "task_id": task_id, "sha256": sha256, "chunk_index": i}
        for i in range(len(chunks))
    ]

    collection.upsert(ids=ids, embeddings=embeddings, documents=chunks, metadatas=metadatas)
    return len(chunks)
