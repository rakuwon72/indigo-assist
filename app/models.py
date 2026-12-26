"""The local embedding model, loaded once. Runs offline after the first download."""
import os, threading
from functools import lru_cache
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
from . import config

_lock = threading.Lock()


@lru_cache(1)
def _embedder():
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(config.EMBED_MODEL, device="cpu")


def embed(texts, kind):
    """kind is "query" or "passage": e5 models need that prefix."""
    with _lock:
        return _embedder().encode([f"{kind}: {t}" for t in texts], normalize_embeddings=True).astype("float32")

