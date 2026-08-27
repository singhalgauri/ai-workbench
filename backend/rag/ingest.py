import os
import glob
import hashlib
from qdrant_client import QdrantClient
from qdrant_client.models import VectorParams, Distance, PointStruct
from sentence_transformers import SentenceTransformer
from pypdf import PdfReader
from docx import Document
import config

def read_txt(filepath):
    with open(filepath, "r", encoding="utf-8") as f:
        return f.read()

def read_pdf(filepath):
    reader = PdfReader(filepath)
    text_parts = []
    for page in reader.pages:
        text_parts.append(page.extract_text() or "")
    return "\n".join(text_parts)

def read_docx(filepath):
    doc = Document(filepath)
    return "\n".join(p.text for p in doc.paragraphs)

def read_document(filepath):
    ext = os.path.splitext(filepath)[1].lower()
    if ext == ".txt":
        return read_txt(filepath)
    elif ext == ".pdf":
        return read_pdf(filepath)
    elif ext == ".docx":
        return read_docx(filepath)
    else:
        return None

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
    patterns = ["*.txt", "*.pdf", "*.docx"]
    files = []
    for pattern in patterns:
        files.extend(glob.glob(os.path.join(folder_path, pattern)))

    print(f"[{source_type}] Found {len(files)} documents in {folder_path}")

    points = []
    all_chunks = []
    chunk_meta = []

    for filepath in files:
        filename = os.path.basename(filepath)
        try:
            text = read_document(filepath)
        except Exception as e:
            print(f"  {filename}: FAILED to read ({e})")
            continue

        if not text or not text.strip():
            print(f"  {filename}: no extractable text, skipping")
            continue

        chunks = chunk_text(text)
        print(f"  {filename}: {len(chunks)} chunks")

        for i, chunk in enumerate(chunks):
            all_chunks.append(chunk)
            chunk_meta.append((filename, i))

    if not all_chunks:
        print(f"[{source_type}] Nothing to ingest")
        return

    print(f"[{source_type}] Embedding {len(all_chunks)} chunks in batch...")
    vectors = model.encode(all_chunks, batch_size=32, show_progress_bar=True)

    for (filename, i), chunk, vector in zip(chunk_meta, all_chunks, vectors):
        points.append(
            PointStruct(
                id=make_id(filename, i),
                vector=vector.tolist(),
                payload={
                    "text": chunk,
                    "source": filename,
                    "source_type": source_type,
                    "chunk_index": i,
                },
            )
        )

    client.upsert(collection_name=config.COLLECTION_NAME, points=points)
    print(f"[{source_type}] Ingested {len(points)} chunks")

def main():
    print("Loading embedding model...")
    model = SentenceTransformer(config.EMBEDDING_MODEL)

    print("Connecting to Qdrant...")
    client = QdrantClient(host=config.QDRANT_HOST, port=config.QDRANT_PORT, timeout=60)

    vector_size = model.get_sentence_embedding_dimension()
    ensure_collection(client, vector_size)

    script_dir = os.path.dirname(os.path.abspath(__file__))
    ingest_folder(os.path.join(script_dir, "sample_docs"), "manual_upload", model, client)

    doc_read_output = "../doc_read/output"
    if os.path.exists(doc_read_output):
        ingest_folder(doc_read_output, "ocr_extracted", model, client)

    doc_write_output = "../doc_write/output"
    if os.path.exists(doc_write_output):
        ingest_folder(doc_write_output, "generated_output", model, client)

if __name__ == "__main__":
    main()