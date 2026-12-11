"""Hybrid retrieval: vector search first, then graph facts seeded by the conditions found."""
import hashlib
import json
from functools import lru_cache

from icmr_qa.embed import embed
from icmr_qa.graph_store import graph_search
from icmr_qa.config import (EMBED_MODEL, GRAPH_BACKEND, REDIS_URL, RETRIEVAL_CACHE_TTL,
                    RETRIEVAL_CACHE_VERSION, VECTOR_BACKEND)
from icmr_qa import vector_store


def vector_search(question, limit=5):
    return vector_store.search(embed([question])[0], limit)


def hybrid_retrieve(question, limit=5, use_graph=True):
    cache = _redis_cache()
    key = _cache_key(question, limit, use_graph)
    if cache is not None:
        try:
            value = cache.get(key)
            if value:
                return json.loads(value)
        except Exception:
            # Redis is an optional optimization; keep retrieval available if it is down.
            pass

    hits = vector_search(question, limit)
    graph = []
    if use_graph:
        seeds = [h.get("condition") for h in hits[:3]]
        graph = graph_search(question, seeds, limit * 6)
    result = {"vector_results": hits, "graph_results": graph}
    if cache is not None and RETRIEVAL_CACHE_TTL > 0:
        try:
            cache.setex(key, RETRIEVAL_CACHE_TTL, json.dumps(result, ensure_ascii=False))
        except Exception:
            pass
    return result


def _cache_key(question, limit, use_graph):
    # Include retrieval settings so different searches never share cached results.
    data = "\x1f".join((RETRIEVAL_CACHE_VERSION, VECTOR_BACKEND, GRAPH_BACKEND, EMBED_MODEL,
                        str(limit), str(bool(use_graph)), " ".join(question.casefold().split())))
    digest = hashlib.sha256(data.encode("utf-8")).hexdigest()
    return f"icmr:retrieval:{digest}"


@lru_cache(maxsize=1)
def _redis_cache():
    if not REDIS_URL:
        return None
    try:
        import redis
        client = redis.Redis.from_url(REDIS_URL, decode_responses=True,
                                      socket_connect_timeout=1, socket_timeout=1)
        client.ping()
        return client
    except Exception:
        # No cache connection should prevent the app from serving guideline searches.
        return None


def clear_retrieval_cache():
    """Delete cached searches after a document or graph index is rebuilt."""
    cache = _redis_cache()
    if cache is None:
        return 0
    removed = 0
    batch = []
    try:
        for key in cache.scan_iter(match="icmr:retrieval:*", count=200):
            batch.append(key)
            if len(batch) >= 200:
                removed += cache.delete(*batch)
                batch.clear()
        if batch:
            removed += cache.delete(*batch)
    except Exception:
        return removed
    return removed
