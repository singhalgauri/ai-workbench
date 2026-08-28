import os
import glob
import hashlib
from pathlib import Path
from typing import Optional, List, Dict, Any

from qdrant_client import QdrantClient
from qdrant_client.models import VectorParams, Distance, PointStruct

try:
    from pypdf import PdfReader
except ImportError:
    PdfReader = None

try:
    from docx import Document
except ImportError:
    Document = None

try:
    from . import config
    from .client import get_qdrant_client, get_embedding_model
except ImportError:
    import config
    from client import get_qdrant_client, get_embedding_model


def read_txt(filepath: str) -> str:
    with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
        return f.read()


def read_pdf(filepath: str) -> str:
    text_parts = []
    if PdfReader is not None:
        try:
            reader = PdfReader(filepath)
            for page in reader.pages:
                extracted = page.extract_text()
                if extracted:
                    text_parts.append(extracted)
        except Exception as e:
            print(f"[RAG PDF] PyPDF extraction warning for {filepath}: {e}")

    extracted_text = "\n".join(text_parts).strip()
    
    # If the PDF is scanned or has no text layer, try OCR / docling
    if len(extracted_text) < 50:
        try:
            from ..ocr.paddle_ocr import run_ocr
            ocr_res = run_ocr(filepath)
            if ocr_res.text.strip():
                print(f"[RAG PDF] Extracted {len(ocr_res.text)} chars via OCR fallback")
                return ocr_res.text
        except Exception:
            pass

        try:
            from ..parser import run_docling
            doc_res = run_docling(filepath)
            if doc_res.text.strip():
                return doc_res.text
        except Exception:
            pass

    return extracted_text


def read_docx(filepath: str) -> str:
    if Document is not None:
        try:
            doc = Document(filepath)
            return "\n".join(p.text for p in doc.paragraphs)
        except Exception as e:
            print(f"[RAG DOCX] python-docx error for {filepath}: {e}")
    return ""


def read_image(filepath: str) -> str:
    """Extract text/tables from scanned images or photos using OCR/Vision."""
    try:
        from ..ocr.paddle_ocr import run_ocr
        res = run_ocr(filepath)
        if res.text.strip():
            return res.text
    except Exception as e:
        print(f"[RAG Image OCR] Warning for {filepath}: {e}")
    return ""


def read_document(filepath: str) -> Optional[str]:
    ext = os.path.splitext(filepath)[1].lower()
    if ext in [".txt", ".md", ".csv", ".json", ".log", ".py", ".html"]:
        return read_txt(filepath)
    elif ext == ".pdf":
        return read_pdf(filepath)
    elif ext in [".docx", ".doc"]:
        return read_docx(filepath)
    elif ext in [".png", ".jpg", ".jpeg", ".webp", ".tiff", ".bmp"]:
        return read_image(filepath)
    else:
        try:
            return read_txt(filepath)
        except Exception:
            return None


def chunk_text(text: str, chunk_size: int = config.CHUNK_SIZE, overlap: int = config.CHUNK_OVERLAP) -> List[str]:
    words = text.split()
    chunks = []
    start = 0
    while start < len(words):
        end = start + chunk_size
        chunk = " ".join(words[start:end])
        if chunk.strip():
            chunks.append(chunk)
        start += max(chunk_size - overlap, 1)
    return chunks


def ensure_collection(client: QdrantClient, vector_size: int):
    existing = [c.name for c in client.get_collections().collections]
    if config.COLLECTION_NAME not in existing:
        client.create_collection(
            collection_name=config.COLLECTION_NAME,
            vectors_config=VectorParams(size=vector_size, distance=Distance.COSINE),
        )


def make_id(filename: str, chunk_index: int) -> int:
    key = f"{filename}::{chunk_index}"
    return int(hashlib.md5(key.encode()).hexdigest()[:16], 16) % (2**63)


def ingest_file(filepath: str, source_type: str = "document_upload") -> Dict[str, Any]:
    """
    Ingests a single file into the Qdrant knowledge base collection.
    Returns a dict with success status, filename, and number of chunks indexed.
    """
    filename = os.path.basename(filepath)
    if not os.path.isfile(filepath):
        return {"status": "error", "error": f"File not found: {filepath}", "chunks": 0}

    try:
        text = read_document(filepath)
    except Exception as e:
        return {"status": "error", "error": f"Failed to extract document: {e}", "chunks": 0}

    if not text or not text.strip():
        return {"status": "warning", "error": "No extractable text found in file", "chunks": 0}

    chunks = chunk_text(text)
    if not chunks:
        return {"status": "warning", "error": "Chunking produced no content", "chunks": 0}

    model = get_embedding_model()
    if model is None:
        return {"status": "error", "error": "Embedding model unavailable", "chunks": 0}

    client = get_qdrant_client()
    vector_size = model.get_sentence_embedding_dimension()
    ensure_collection(client, vector_size)

    vectors = model.encode(chunks, batch_size=32, show_progress_bar=False)

    points = []
    for i, (chunk, vector) in enumerate(zip(chunks, vectors)):
        points.append(
            PointStruct(
                id=make_id(filename, i),
                vector=vector.tolist(),
                payload={
                    "text": chunk,
                    "source": filename,
                    "source_type": source_type,
                    "filepath": os.path.abspath(filepath),
                    "chunk_index": i,
                },
            )
        )

    client.upsert(collection_name=config.COLLECTION_NAME, points=points)
    print(f"[RAG Ingest] Ingested '{filename}': {len(points)} chunks into Qdrant '{config.COLLECTION_NAME}'")
    return {
        "status": "success",
        "filename": filename,
        "chunks": len(points),
        "total_words": len(text.split()),
    }


def ingest_folder(folder_path: str, source_type: str = "manual_upload") -> int:
    patterns = ["*.txt", "*.pdf", "*.docx", "*.doc", "*.md", "*.png", "*.jpg", "*.jpeg"]
    files = []
    for pattern in patterns:
        files.extend(glob.glob(os.path.join(folder_path, pattern)))

    print(f"[{source_type}] Found {len(files)} documents in {folder_path}")
    total_indexed = 0
    for f in files:
        res = ingest_file(f, source_type=source_type)
        if res.get("status") == "success":
            total_indexed += res.get("chunks", 0)
    return total_indexed


def main():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    sample_docs = os.path.join(script_dir, "sample_docs")
    if os.path.exists(sample_docs):
        ingest_folder(sample_docs, "sample_docs")

    uploads_dir = os.path.join(script_dir, "..", "..", "uploads")
    if os.path.exists(uploads_dir):
        ingest_folder(uploads_dir, "uploads")


if __name__ == "__main__":
    main()