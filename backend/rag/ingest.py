import os
import glob
import hashlib
from qdrant_client import QdrantClient
from qdrant_client.models import VectorParams, Distance, PointStruct
from sentence_transformers import SentenceTransformer
import config

def chunk_text(text, chunk_size=config.CHUNK_SIZE, overlap=config.CHUNK_OVERLAP):
    words = text.split()
    chunks = []
    start = 0
    while start < len(words):
        end = start + chunk_size
        chunk = " ".join(words[start:end])
        chunks.append(chunk)
        start += chunk_size - overlap
    return chunks

def ensure_collection(client, vector_size):
    if not client.collection_exists(config.COLLECTION_NAME):
        client.create_collection(
            collection_name=config.COLLECTION_NAME,
            vectors_config=VectorParams(size=vector_size, distance=Distance.COSINE),
        )

def make_id(filename, chunk_index):
    key = f"{filename}::{chunk_index}"
    return int(hashlib.md5(key.encode()).hexdigest()[:16], 16) % (2**63)

def ingest_folder(folder_path, source_type, model, client):
    files = glob.glob(os.path.join(folder_path, "*.txt"))
    print(f"[{source_type}] Found {len(files)} documents in {folder_path}")

    points = []

    for filepath in files:
        filename = os.path.basename(filepath)
        with open(filepath, "r", encoding="utf-8") as f:
            text = f.read()

        chunks = chunk_text(text)
        print(f"  {filename}: {len(chunks)} chunks")

        for i, chunk in enumerate(chunks):
            vector = model.encode(chunk).tolist()
            points.append(
                PointStruct(
                    id=make_id(filename, i),
                    vector=vector,
                    payload={
                        "text": chunk,
                        "source": filename,
                        "source_type": source_type,
                        "chunk_index": i,
                    },
                )
            )

    if points:
        client.upsert(collection_name=config.COLLECTION_NAME, points=points)
        print(f"[{source_type}] Ingested {len(points)} chunks")
    else:
        print(f"[{source_type}] Nothing to ingest")

def main():
    print("Loading embedding model...")
    model = SentenceTransformer(config.EMBEDDING_MODEL)

    print("Connecting to Qdrant...")
    client = QdrantClient(host=config.QDRANT_HOST, port=config.QDRANT_PORT, timeout=60)

    vector_size = model.get_sentence_embedding_dimension()
    ensure_collection(client, vector_size)

    ingest_folder("sample_docs", "manual_upload", model, client)

    doc_read_output = "../doc_read/output"
    if os.path.exists(doc_read_output):
        ingest_folder(doc_read_output, "ocr_extracted", model, client)

    doc_write_output = "../doc_write/output"
    if os.path.exists(doc_write_output):
        ingest_folder(doc_write_output, "generated_output", model, client)

if __name__ == "__main__":
    main()