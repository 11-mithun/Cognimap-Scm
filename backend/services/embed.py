"""Optional dense retrieval: sentence embeddings (all-MiniLM-L6-v2) in a FAISS index. TF-IDF stays the default and needs no model.

EMBEDDER=tfidf (default)  never imports or loads a model.
EMBEDDER=minilm           loads EMBED_MODEL through sentence-transformers; the first run downloads the weights (about 90 MB, no account).
EMBEDDER=auto             uses the model only when sentence-transformers is installed and the weights are already in the local cache.
Any failure (package missing, no network for the weights, bad model name) logs one warning and returns None, so retrieval falls back to TF-IDF.
Extras: pip install -r requirements-dense.txt.   Check on a machine with internet: python -m services.embed --check
"""
from __future__ import annotations

import logging
import sys
import time

import numpy as np

from config import get_settings

log = logging.getLogger("embed")
_state: dict = {}


class DenseEncoder:
    """sentence-transformers wrapper; vectors are float32 and L2-normalised, so the inner product is the cosine."""

    def __init__(self, model, name: str):
        self._m, self.name = model, name.split("/")[-1]
        self.dim = int(model.get_sentence_embedding_dimension())

    def encode(self, texts: list[str]) -> np.ndarray:
        v = self._m.encode(list(texts), batch_size=32, convert_to_numpy=True, normalize_embeddings=True, show_progress_bar=False)
        return np.asarray(v, dtype="float32").reshape(len(texts), -1)


def _load(model_name: str, local_only: bool) -> DenseEncoder:
    from sentence_transformers import SentenceTransformer  # optional dependency (requirements-dense.txt)
    return DenseEncoder(SentenceTransformer(model_name, device="cpu", local_files_only=local_only), model_name)


def get_encoder() -> DenseEncoder | None:
    """The dense encoder for the current settings, or None (TF-IDF). The outcome is cached per setting, so a failure is not retried on every request."""
    s = get_settings(); mode = (s.embedder or "tfidf").strip().lower(); key = (mode, s.embed_model)
    if _state.get("key") == key:
        return _state.get("enc")
    enc = None
    if mode in ("minilm", "auto"):
        try:
            enc = _load(s.embed_model, local_only=(mode == "auto"))
        except Exception as e:  # noqa: BLE001  ImportError (extras missing), OSError (weights unreachable), ValueError (bad model name)
            log.warning("dense encoder unavailable (%s: %s); using TF-IDF", type(e).__name__, str(e)[:160])
    elif mode != "tfidf":
        log.warning("unknown EMBEDDER=%r (use tfidf, minilm or auto); using TF-IDF", mode)
    _state.update(key=key, enc=enc)
    return enc


class VectorIndex:
    """Inner-product index over L2-normalised float32 vectors: FAISS IndexFlatIP when installed, exact numpy otherwise."""

    def __init__(self, vectors: np.ndarray):
        self.v = np.ascontiguousarray(vectors, dtype="float32"); self.n = len(self.v); self._f = None
        if self.n:
            try:
                import faiss
                self._f = faiss.IndexFlatIP(self.v.shape[1]); self._f.add(self.v)
            except Exception:  # noqa: BLE001  faiss is an optional extra; numpy is exact and plenty for a few hundred documents
                self._f = None

    @property
    def backend(self) -> str:
        return "faiss" if self._f is not None else "numpy"

    def search(self, q: np.ndarray, k: int) -> tuple[np.ndarray, np.ndarray]:
        k = min(k, self.n)
        if k <= 0:
            return np.zeros(0, dtype="float32"), np.zeros(0, dtype="int64")
        q = np.ascontiguousarray(q, dtype="float32").reshape(1, -1)
        if self._f is not None:
            s, i = self._f.search(q, k)
            return s[0], i[0]
        s = self.v @ q[0]; i = np.argsort(-s)[:k]
        return s[i], i


def check() -> int:
    """Self-test for the owner's machine: which encoder loads, how fast, and a tiny paraphrase search."""
    s = get_settings(); t0 = time.time()
    if (s.embedder or "tfidf").strip().lower() == "tfidf":
        print("EMBEDDER=tfidf (default): the dense encoder is off. Set EMBEDDER=minilm (needs requirements-dense.txt and internet once) and run this again.")
        return 0
    enc = get_encoder()
    if enc is None:
        print("FAIL: the dense encoder did not load (see the warning above); retrieval falls back to TF-IDF.")
        return 1
    texts = ["steel supplier financial risk", "which vendors may default on payments", "carbon footprint of a rail lot"]
    ix = VectorIndex(enc.encode(texts)); sc, ids = ix.search(enc.encode(["vendor bankruptcy exposure"]), 2)
    print(f"OK: {enc.name} dim={enc.dim} index={ix.backend} load+encode {time.time() - t0:.1f}s; best matches for 'vendor bankruptcy exposure': {[texts[i] for i in ids]} scores {np.round(sc, 2).tolist()}")
    return 0


if __name__ == "__main__":
    sys.exit(check() if "--check" in sys.argv else print(__doc__) or 0)
