"""Reusable vector indexing operation."""
import json

from icmr_qa.config import CHUNKS_FILE, EMBED_DIM, VECTOR_BACKEND
from icmr_qa.embed import embed
from icmr_qa import vector_store


def index_vectors():
    with open(CHUNKS_FILE, encoding="utf-8") as source:
        chunks = [json.loads(line) for line in source if line.strip()]
    if not chunks:
        raise RuntimeError("chunks.jsonl is empty. Run the parse command first.")

    vectors, batch_size = [], 64
    for start in range(0, len(chunks), batch_size):
        batch_vectors = embed([chunk["text"] for chunk in chunks[start:start + batch_size]])
        if not batch_vectors or len(batch_vectors[0]) != EMBED_DIM:
            actual = len(batch_vectors[0]) if batch_vectors else 0
            raise ValueError(f"embedding dim {actual} != EMBED_DIM {EMBED_DIM}")
        vectors.extend(batch_vectors)
        print(f"embedded {min(start + batch_size, len(chunks))}/{len(chunks)}")

    count = vector_store.build(chunks, vectors)
    vector_store.refresh_index()
    from icmr_qa.retrieve import clear_retrieval_cache
    clear_retrieval_cache()
    print(f"backend={VECTOR_BACKEND} | stored points: {count} | chunks: {len(chunks)} | match: {count == len(chunks)}")
    return count
