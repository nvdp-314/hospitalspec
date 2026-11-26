"""ChromaDB access and multi-query retrieval.

retrieve() runs several queries, then merges the results round-robin
(rank 1 of every query, then rank 2, ...) and removes duplicates. That way
each query contributes its best chunks instead of one query dominating.
"""
from functools import lru_cache

import chromadb

from config import CHROMA_DIR, HOSPITAL_COLLECTION, SDLC_COLLECTION
from vectorstore.embeddings import embed


@lru_cache(maxsize=1)
def get_client():
    CHROMA_DIR.mkdir(parents=True, exist_ok=True)
    return chromadb.PersistentClient(path=str(CHROMA_DIR))


def get_collection(name: str):
    return get_client().get_collection(name)


def collection_counts() -> dict[str, int]:
    """Number of chunks in each collection (0 if ingestion hasn't been run)."""
    counts = {}
    for name in (HOSPITAL_COLLECTION, SDLC_COLLECTION):
        try:
            counts[name] = get_collection(name).count()
        except Exception:
            counts[name] = 0
    return counts


def retrieve(collection_name: str, queries: list[str], k_per_query: int, max_total: int) -> list[dict]:
    """Return up to `max_total` unique chunks for a list of queries.

    Each result: {id, text, source, page, score (cosine similarity), queries}.
    """
    queries = [q.strip() for q in queries if q and q.strip()]
    collection = get_collection(collection_name)
    k = min(k_per_query, collection.count())
    if not queries or k == 0:
        return []

    result = collection.query(
        query_embeddings=embed(queries).tolist(),
        n_results=k,
        include=["documents", "metadatas", "distances"],
    )

    per_query = []
    for qi, query in enumerate(queries):
        hits = []
        for cid, doc, meta, dist in zip(result["ids"][qi], result["documents"][qi],
                                        result["metadatas"][qi], result["distances"][qi]):
            hits.append({
                "id": cid,
                "text": doc,
                "source": (meta or {}).get("source", cid.split("#")[0]),
                "page": (meta or {}).get("page", 1),
                "score": round(1 - float(dist), 4),  # cosine distance -> similarity
                "queries": [query],
            })
        per_query.append(hits)

    merged, order = {}, []
    for rank in range(k):
        for hits in per_query:
            if rank >= len(hits):
                continue
            hit = hits[rank]
            if hit["id"] in merged:
                existing = merged[hit["id"]]
                existing["score"] = max(existing["score"], hit["score"])
                if hit["queries"][0] not in existing["queries"]:
                    existing["queries"].append(hit["queries"][0])
            else:
                merged[hit["id"]] = hit
                order.append(hit["id"])
    return [merged[i] for i in order[:max_total]]


def format_chunks(chunks: list[dict]) -> str:
    """Render chunks for a prompt, each headed by its citable id."""
    if not chunks:
        return "(no passages retrieved)"
    return "\n\n".join(
        f"[{c['id']}] (source: {c['source']}, page {c.get('page', 1)})\n{c['text']}" for c in chunks
    )
