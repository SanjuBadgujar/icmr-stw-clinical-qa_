"""Embeddings via fastembed (ONNX, no PyTorch). Same function is used for indexing and querying."""
import hashlib
import os
from functools import lru_cache

from icmr_qa.config import EMBED_DIM, EMBED_MODEL


@lru_cache(maxsize=1)
def _model():
    from fastembed import TextEmbedding
    return TextEmbedding(EMBED_MODEL)


def _fake(text):
    """Deterministic bag-of-words vectors. ONLY for offline smoke tests (FAKE_EMBED=1)."""
    import numpy as np
    v = np.zeros(EMBED_DIM, dtype="float32")
    for w in text.lower().split():
        w = "".join(ch for ch in w if ch.isalnum())
        if w:
            seed = int(hashlib.md5(w.encode()).hexdigest()[:8], 16)
            v += np.random.default_rng(seed).standard_normal(EMBED_DIM).astype("float32")
    n = float(np.linalg.norm(v))
    return (v / n if n else v).tolist()


def embed(texts):
    texts = list(texts)
    if os.getenv("FAKE_EMBED") == "1":
        return [_fake(t) for t in texts]
    return [v.tolist() for v in _model().embed(texts)]
