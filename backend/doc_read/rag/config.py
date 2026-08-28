import os
from pathlib import Path

# Backend root directory
BACKEND_DIR = Path(__file__).resolve().parent.parent.parent

# Qdrant configuration
QDRANT_HOST = os.environ.get("QDRANT_HOST", "127.0.0.1")
QDRANT_PORT = int(os.environ.get("QDRANT_PORT", "6333"))
QDRANT_URL = os.environ.get("QDRANT_URL", f"http://{QDRANT_HOST}:{QDRANT_PORT}")
# Embedded storage directory for Qdrant if no standalone server is running
QDRANT_STORAGE_PATH = os.environ.get("QDRANT_STORAGE_PATH", str(BACKEND_DIR / "qdrant_db"))

COLLECTION_NAME = os.environ.get("QDRANT_COLLECTION", "knowledge_base")
EMBEDDING_MODEL = os.environ.get("EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")
CHUNK_SIZE = int(os.environ.get("KB_CHUNK_SIZE", "150"))  # in words / tokens
CHUNK_OVERLAP = int(os.environ.get("KB_CHUNK_OVERLAP", "50"))
SCORE_THRESHOLD = float(os.environ.get("KB_SCORE_THRESHOLD", "0.35"))