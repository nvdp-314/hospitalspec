"""One-time ingestion: read documents, clean, chunk, embed and store in ChromaDB.

Run from the project root:

    python -m vectorstore.ingest                 # rebuild both collections
    python -m vectorstore.ingest --only hospital # just the hospital documents
    python -m vectorstore.ingest --test-query "patient consent"

Re-run it whenever you add, remove or change a document. Each run rebuilds
the collection from scratch, so chunk ids always match the current files.
"""
import argparse
from pathlib import Path

from config import (HOSPITAL_COLLECTION, HOSPITAL_DOCS_DIR, SDLC_COLLECTION,
                    SDLC_DOCS_DIR)
from vectorstore.chunking import build_chunks, list_documents
from vectorstore.embeddings import embed
from vectorstore.retriever import get_client, retrieve

BATCH_SIZE = 200


def ingest_collection(name: str, folder: Path) -> int:
    files = list_documents(folder)
    if not files:
        print(f"[{name}] no documents found in {folder}. Skipping.")
        return 0

    client = get_client()
    try:
        client.delete_collection(name)
    except Exception:
        pass  # didn't exist yet
    collection = client.create_collection(name, metadata={"hnsw:space": "cosine"})

    all_chunks = []
    for path in files:
        chunks = build_chunks(path)
        if not chunks:
            print(f"  ! {path.name}: no text extracted (is it a scanned PDF? OCR it first)")
            continue
        avg = sum(len(c["text"]) for c in chunks) // len(chunks)
        print(f"  {path.name}: {len(chunks)} chunks (avg {avg} chars)")
        all_chunks.extend(chunks)

    for start in range(0, len(all_chunks), BATCH_SIZE):
        batch = all_chunks[start:start + BATCH_SIZE]
        collection.add(
            ids=[c["id"] for c in batch],
            documents=[c["text"] for c in batch],
            metadatas=[{"source": c["source"], "chunk_no": c["chunk_no"], "page": c["page"]} for c in batch],
            embeddings=embed([c["text"] for c in batch]).tolist(),
        )
    print(f"[{name}] stored {len(all_chunks)} chunks from {len(files)} file(s).")
    return len(all_chunks)


def test_query(query: str, k: int = 3) -> None:
    print(f'\nTest query: "{query}"')
    for hit in retrieve(HOSPITAL_COLLECTION, [query], k, k):
        preview = hit["text"][:220].replace("\n", " ")
        print(f"  {hit['score']:.3f}  [{hit['id']}]  {preview}...")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the ChromaDB collections.")
    parser.add_argument("--only", choices=["hospital", "sdlc"], help="ingest one collection only")
    parser.add_argument("--test-query", action="append", default=[],
                        help="run a retrieval query against hospital_docs after ingesting")
    args = parser.parse_args()

    hospital_count = 0
    if args.only in (None, "hospital"):
        print("Ingesting hospital documents...")
        hospital_count = ingest_collection(HOSPITAL_COLLECTION, HOSPITAL_DOCS_DIR)
    if args.only in (None, "sdlc"):
        print("Ingesting SDLC criteria guide...")
        ingest_collection(SDLC_COLLECTION, SDLC_DOCS_DIR)

    queries = args.test_query or ["patient consent", "appointment reminder", "audit log"]
    if hospital_count:
        for q in queries:
            test_query(q)


if __name__ == "__main__":
    main()
