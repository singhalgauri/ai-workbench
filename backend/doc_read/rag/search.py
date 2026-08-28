import os
from typing import List, Dict, Any

try:
    from . import config
    from .client import get_qdrant_client, get_embedding_model
except ImportError:
    import config
    from client import get_qdrant_client, get_embedding_model


def kb_search(query: str, top_k: int = 4, score_threshold: float = config.SCORE_THRESHOLD) -> List[Dict[str, Any]]:
    """
    Searches the knowledge base collection in Qdrant for chunks relevant to the user query.
    Returns a list of dicts with text, source filename, chunk index, and relevance score.
    """
    if not query or not query.strip():
        return []

    try:
        client = get_qdrant_client()
        collections = [c.name for c in client.get_collections().collections]
        if config.COLLECTION_NAME not in collections:
            return []

        model = get_embedding_model()
        if model is None:
            return []

        query_vector = model.encode(query).tolist()

        results = client.search(
            collection_name=config.COLLECTION_NAME,
            query_vector=query_vector,
            limit=top_k,
        )

        output = []
        for r in results:
            if r.score >= score_threshold:
                payload = r.payload or {}
                output.append({
                    "text": payload.get("text", ""),
                    "source": payload.get("source", "unknown"),
                    "filepath": payload.get("filepath", ""),
                    "chunk_index": payload.get("chunk_index", 0),
                    "score": float(r.score),
                })

        if output:
            print(f"[RAG Search] Query '{query[:50]}' matched {len(output)} chunks in Qdrant (top score={output[0]['score']:.3f})")
        return output
    except Exception as e:
        print(f"[RAG Search] Warning during search: {e}")
        return []


def get_kb_collection_info() -> Dict[str, Any]:
    """Returns metadata about the current Qdrant knowledge base collection."""
    try:
        client = get_qdrant_client()
        collections = [c.name for c in client.get_collections().collections]
        if config.COLLECTION_NAME not in collections:
            return {"exists": False, "points_count": 0}
        
        info = client.get_collection(config.COLLECTION_NAME)
        return {
            "exists": True,
            "points_count": info.points_count or 0,
            "status": str(info.status),
        }
    except Exception as e:
        return {"exists": False, "error": str(e), "points_count": 0}


if __name__ == "__main__":
    print("Ask a question about the knowledge base (type exit to quit)")
    while True:
        try:
            query = input("Your question: ")
        except (EOFError, KeyboardInterrupt):
            break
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