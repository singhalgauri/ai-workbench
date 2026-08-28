import os
from typing import Optional
from qdrant_client import QdrantClient

try:
    from sentence_transformers import SentenceTransformer
except ImportError:
    SentenceTransformer = None

try:
    from . import config
except ImportError:
    import config

_client: Optional[QdrantClient] = None
_model: Optional[SentenceTransformer] = None


def get_qdrant_client() -> QdrantClient:
    """Singleton Qdrant client for the process, avoiding lock contention on embedded disk storage."""
    global _client
    if _client is not None:
        return _client

    # 1. Try network server first if available
    try:
        c = QdrantClient(host=config.QDRANT_HOST, port=config.QDRANT_PORT, timeout=2)
        c.get_collections()
        _client = c
        print(f"[Qdrant Client] Connected to standalone Qdrant at {config.QDRANT_HOST}:{config.QDRANT_PORT}")
        return _client
    except Exception:
        pass

    # 2. Local embedded persistent disk storage
    os.makedirs(config.QDRANT_STORAGE_PATH, exist_ok=True)
    _client = QdrantClient(path=config.QDRANT_STORAGE_PATH)
    print(f"[Qdrant Client] Using embedded on-disk Qdrant at {config.QDRANT_STORAGE_PATH}")
    return _client


def get_embedding_model() -> Optional[SentenceTransformer]:
    """Singleton SentenceTransformer model."""
    global _model
    if _model is not None:
        return _model

    if SentenceTransformer is not None:
        print(f"[Embedding Model] Loading {config.EMBEDDING_MODEL}...")
        _model = SentenceTransformer(config.EMBEDDING_MODEL)
    return _model
