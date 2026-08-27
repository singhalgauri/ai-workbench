from qdrant_client import QdrantClient
from sentence_transformers import SentenceTransformer
import config

_model = None
_client = None

SCORE_THRESHOLD = 0.5

def _get_model():
    global _model
    if _model is None:
        _model = SentenceTransformer(config.EMBEDDING_MODEL)
    return _model

def _get_client():
    global _client
    if _client is None:
        _client = QdrantClient(host=config.QDRANT_HOST, port=config.QDRANT_PORT, timeout=60)
    return _client

def kb_search(query, top_k=3, score_threshold=SCORE_THRESHOLD):
    model = _get_model()
    client = _get_client()

    query_vector = model.encode(query).tolist()

    results = client.search(
        collection_name=config.COLLECTION_NAME,
        query_vector=query_vector,
        limit=top_k,
    )

    output = []
    for r in results:
        if r.score >= score_threshold:
            output.append({
                "text": r.payload["text"],
                "source": r.payload["source"],
                "chunk_index": r.payload["chunk_index"],
                "score": r.score,
            })
    return output

if __name__ == "__main__":
    print("Ask a question about the knowledge base (type exit to quit)")
    while True:
        query = input("Your question: ")
        if query.strip().lower() == "exit":
            break
        results = kb_search(query)
        if not results:
            print("No relevant results found in the knowledge base.")
            continue
        for r in results:
            print(f"[{r['source']} chunk {r['chunk_index']}] score={r['score']:.3f}")
            print(r["text"][:300])
            print("---")