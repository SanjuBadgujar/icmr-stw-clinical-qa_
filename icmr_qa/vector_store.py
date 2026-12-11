"""Vector store with three free backends. Metadata is stored next to every vector.

pgvector : Postgres + pgvector on Supabase (free tier). Table columns hold the metadata.
qdrant   : Qdrant local mode, a folder on disk (no account, no server)
numpy    : vectors.npy + payloads.jsonl (no extra dependency, nothing can lock or break)
"""
import atexit
import json
import os
import re
import shutil
import tempfile
import uuid
from functools import lru_cache

import numpy as np

from icmr_qa.config import (COLLECTION, EMBED_DIM, PG_TABLE, QDRANT_PATH, SUPABASE_DB_URL,
                    VECTOR_BACKEND, VECTOR_DIR)


def build(chunks, vectors):
    """Create a fresh index. Returns the number of stored points."""
    if VECTOR_BACKEND == "pgvector":
        return _build_pg(chunks, vectors)
    if VECTOR_BACKEND == "numpy":
        return _build_numpy(chunks, vectors)
    return _build_qdrant(chunks, vectors)


def search(vector, limit=5):
    """Return [{'score': float, **chunk_payload}] best first."""
    if VECTOR_BACKEND == "pgvector":
        return _search_pg(vector, limit)
    if VECTOR_BACKEND == "numpy":
        return _search_numpy(vector, limit)
    return _search_qdrant(vector, limit)


def refresh_index():
    """Close cached readers after replacing the underlying vector index."""
    global _pg
    _load_numpy.cache_clear()
    try:
        if _qdrant.cache_info().currsize:
            _qdrant().close()
    finally:
        _qdrant.cache_clear()
    if _pg is not None:
        try:
            if not _pg.closed:
                _pg.close()
        finally:
            _pg = None


# ---------------- numpy ----------------
def _build_numpy(chunks, vectors):
    shutil.rmtree(VECTOR_DIR, ignore_errors=True)
    os.makedirs(VECTOR_DIR, exist_ok=True)
    m = np.asarray(vectors, dtype="float32")
    m = m / np.clip(np.linalg.norm(m, axis=1, keepdims=True), 1e-9, None)
    np.save(f"{VECTOR_DIR}/vectors.npy", m)
    with open(f"{VECTOR_DIR}/payloads.jsonl", "w", encoding="utf-8") as f:
        for c in chunks:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    return len(chunks)


@lru_cache(maxsize=1)
def _load_numpy():
    if not os.path.isdir(VECTOR_DIR):
        raise FileNotFoundError(f"{VECTOR_DIR} not found. Run: python manage.py index-vectors")
    m = np.load(f"{VECTOR_DIR}/vectors.npy")
    with open(f"{VECTOR_DIR}/payloads.jsonl", encoding="utf-8") as f:
        payloads = [json.loads(line) for line in f if line.strip()]
    return m, payloads


def _search_numpy(vector, limit):
    m, payloads = _load_numpy()
    q = np.asarray(vector, dtype="float32")
    q = q / max(float(np.linalg.norm(q)), 1e-9)
    scores = m @ q
    idx = np.argsort(-scores)[:limit]
    return [{"score": float(scores[i]), **payloads[i]} for i in idx]


# ---------------- qdrant (local folder) ----------------
def _build_qdrant(chunks, vectors):
    from qdrant_client import QdrantClient, models
    shutil.rmtree(QDRANT_PATH, ignore_errors=True)
    client = QdrantClient(path=QDRANT_PATH)
    client.create_collection(COLLECTION, vectors_config=models.VectorParams(
        size=EMBED_DIM, distance=models.Distance.COSINE))
    B = 64
    for i in range(0, len(chunks), B):
        client.upsert(COLLECTION, points=[
            models.PointStruct(id=str(uuid.uuid5(uuid.NAMESPACE_URL, c["chunk_id"])), vector=v, payload=c)
            for c, v in zip(chunks[i:i + B], vectors[i:i + B])], wait=True)
    n = client.count(COLLECTION, exact=True).count
    client.close()
    return n


@lru_cache(maxsize=1)
def _qdrant():
    from qdrant_client import QdrantClient
    if not os.path.isdir(QDRANT_PATH):
        raise FileNotFoundError(f"{QDRANT_PATH} not found. Run: python manage.py index-vectors")
    # read from a private copy: no folder lock, works even if the repo folder is read-only
    work = tempfile.mkdtemp(prefix="qdrant_")
    shutil.copytree(QDRANT_PATH, work, dirs_exist_ok=True, ignore=shutil.ignore_patterns(".lock"))
    atexit.register(lambda: shutil.rmtree(work, ignore_errors=True))
    return QdrantClient(path=work)


def _search_qdrant(vector, limit):
    res = _qdrant().query_points(COLLECTION, query=vector, limit=limit, with_payload=True)
    return [{"score": p.score, **(p.payload or {})} for p in res.points]


# ---------------- pgvector (Supabase / any Postgres with pgvector) ----------------
_pg = None


def _pg_table():
    if not re.fullmatch(r"[a-z_][a-z0-9_]*", PG_TABLE):
        raise ValueError("PG_TABLE must be lowercase letters, digits and underscores")
    return PG_TABLE


def _pg_url():
    if not SUPABASE_DB_URL:
        raise RuntimeError("SUPABASE_DB_URL is not set. Use the Supabase *Session pooler* connection string.")
    url = SUPABASE_DB_URL
    if "sslmode" not in url and "supabase" in url:
        url += ("&" if "?" in url else "?") + "sslmode=require"
    return url


def _pg_connect():
    import psycopg
    # prepare_threshold=None: no prepared statements (required behind Supabase's transaction pooler)
    return psycopg.connect(_pg_url(), autocommit=True, prepare_threshold=None, connect_timeout=15)


def _get_pg():
    global _pg
    if _pg is None or _pg.closed:
        _pg = _pg_connect()
    return _pg


def _vec(v):
    return "[" + ",".join(f"{float(x):.7g}" for x in v) + "]"


def _build_pg(chunks, vectors):
    t = _pg_table()
    with _pg_connect() as conn:
        cur = conn.cursor()
        cur.execute("CREATE EXTENSION IF NOT EXISTS vector")
        cur.execute(f"DROP TABLE IF EXISTS {t}")
        cur.execute(f"""CREATE TABLE {t} (
            chunk_id text PRIMARY KEY, text text NOT NULL, specialty text, condition text,
            icd text, section text, page int, source text,
            embedding vector({EMBED_DIM}) NOT NULL)""")
        # Supabase exposes the public schema through its REST API: lock the table down.
        # Our direct Postgres connection (postgres role) is not affected by RLS.
        cur.execute(f"ALTER TABLE {t} ENABLE ROW LEVEL SECURITY")
        rows = [(c["chunk_id"], c["text"], c.get("specialty"), c.get("condition"), c.get("icd"),
                 c.get("section"), c.get("page"), c.get("source"), _vec(v))
                for c, v in zip(chunks, vectors)]
        sql = (f"INSERT INTO {t} (chunk_id,text,specialty,condition,icd,section,page,source,embedding) "
               "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s::vector)")
        for i in range(0, len(rows), 200):
            cur.executemany(sql, rows[i:i + 200])
        cur.execute(f"CREATE INDEX ON {t} USING hnsw (embedding vector_cosine_ops)")
        cur.execute(f"CREATE INDEX ON {t} (condition)")
        cur.execute(f"ANALYZE {t}")
        cur.execute(f"SELECT count(*) FROM {t}")
        return cur.fetchone()[0]


def _search_pg(vector, limit):
    import psycopg
    t, v = _pg_table(), _vec(vector)
    sql = (f"SELECT chunk_id, text, specialty, condition, icd, section, page, source, "
           f"1 - (embedding <=> %s::vector) AS score FROM {t} "
           f"ORDER BY embedding <=> %s::vector LIMIT %s")
    for attempt in (1, 2):
        try:
            cur = _get_pg().cursor()
            cur.execute(sql, (v, v, limit))
            cols = [d.name for d in cur.description]
            return [dict(zip(cols, r)) for r in cur.fetchall()]
        except (psycopg.OperationalError, psycopg.InterfaceError):
            global _pg
            _pg = None                       # idle connection was dropped: reconnect once
            if attempt == 2:
                raise
