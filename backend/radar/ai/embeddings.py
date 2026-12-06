"""Embedding providers. All return L2-normalised float32 vectors of EMBED_DIM (384) dimensions."""

from __future__ import annotations

import hashlib
import logging
import re
import threading
from abc import ABC, abstractmethod

import httpx
import numpy as np

from radar.config import Settings, get_settings
from radar.models import EMBED_DIM

log = logging.getLogger(__name__)

_WORD = re.compile(r"[a-z0-9][a-z0-9+#.\-]*|[㐀-鿿]", re.I)


def _normalise(matrix: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return (matrix / norms).astype(np.float32)


class Embedder(ABC):
    name: str = ""
    dim: int = EMBED_DIM

    @abstractmethod
    def embed(self, texts: list[str]) -> np.ndarray:
        ...

    def embed_one(self, text: str) -> np.ndarray:
        return self.embed([text])[0]


class HashingEmbedder(Embedder):
    """Deterministic, offline feature-hashing embedder (words, word bigrams, CJK character bigrams).

    Good enough for near-duplicate detection and tests; semantic quality is far below a neural model.
    """

    name = "hashing-v1"

    def embed(self, texts: list[str]) -> np.ndarray:
        out = np.zeros((len(texts), self.dim), dtype=np.float32)
        for row, text in enumerate(texts):
            tokens = [t.lower() for t in _WORD.findall(text or "")]
            features = tokens + [f"{a} {b}" for a, b in zip(tokens, tokens[1:], strict=False)]
            for feature in features:
                digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
                index = int.from_bytes(digest[:4], "little") % self.dim
                sign = 1.0 if digest[4] & 1 else -1.0
                out[row, index] += sign
        return _normalise(out)


class FastEmbedEmbedder(Embedder):
    def __init__(self, model_name: str, cache_dir: str):
        from fastembed import TextEmbedding

        self.name = f"fastembed:{model_name}"
        self._model = TextEmbedding(model_name=model_name, cache_dir=cache_dir)
        self._lock = threading.Lock()

    def embed(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        with self._lock:
            vectors = list(self._model.embed([t or " " for t in texts], batch_size=32))
        matrix = np.asarray(vectors, dtype=np.float32)
        if matrix.shape[1] != self.dim:
            raise ValueError(f"{self.name} returned {matrix.shape[1]} dimensions, expected {self.dim}")
        return _normalise(matrix)


class OllamaEmbedder(Embedder):
    def __init__(self, model_name: str, base_url: str):
        self.name = f"ollama:{model_name}"
        self.model_name = model_name
        self.base_url = base_url.rstrip("/")

    def embed(self, texts: list[str]) -> np.ndarray:
        resp = httpx.post(f"{self.base_url}/api/embed", json={"model": self.model_name, "input": texts}, timeout=120)
        resp.raise_for_status()
        matrix = np.asarray(resp.json()["embeddings"], dtype=np.float32)
        if matrix.shape[1] != self.dim:
            raise ValueError(f"{self.name} returned {matrix.shape[1]} dimensions, expected {self.dim}")
        return _normalise(matrix)


class OpenAIEmbedder(Embedder):
    def __init__(self, model_name: str, api_key: str, base_url: str = "https://api.openai.com/v1"):
        self.name = f"openai:{model_name}"
        self.model_name = model_name
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")

    def embed(self, texts: list[str]) -> np.ndarray:
        resp = httpx.post(
            f"{self.base_url}/embeddings",
            json={"model": self.model_name, "input": texts, "dimensions": self.dim},
            headers={"Authorization": f"Bearer {self.api_key}"},
            timeout=60,
        )
        resp.raise_for_status()
        data = sorted(resp.json()["data"], key=lambda d: d["index"])
        return _normalise(np.asarray([d["embedding"] for d in data], dtype=np.float32))


_lock = threading.Lock()
_instance: Embedder | None = None
_status: dict[str, str] = {"provider": "uninitialised", "detail": ""}


def build_embedder(settings: Settings) -> Embedder:
    provider = settings.embedding_provider
    if provider == "hashing":
        return HashingEmbedder()
    if provider == "ollama":
        return OllamaEmbedder(settings.embedding_model, settings.ollama_base_url)
    if provider == "openai" and settings.openai_api_key:
        return OpenAIEmbedder(settings.embedding_model, settings.openai_api_key.get_secret_value())
    return FastEmbedEmbedder(settings.embedding_model, settings.model_cache_dir)


def get_embedder() -> Embedder:
    """Process-wide embedder. Falls back to the hashing embedder (and reports it) if loading fails."""
    global _instance
    with _lock:
        if _instance is None:
            settings = get_settings()
            try:
                _instance = build_embedder(settings)
                _instance.embed(["warm-up"])
                _status.update(provider=_instance.name, detail="ok")
            except Exception as exc:  # noqa: BLE001 - any load failure degrades to the offline embedder
                log.warning("embedding provider unavailable, using hashing fallback: %s", exc)
                _instance = HashingEmbedder()
                _status.update(provider=_instance.name, detail=f"fallback: {exc}"[:300])
        return _instance


def embedder_status() -> dict[str, str]:
    return dict(_status)


def reset_embedder(instance: Embedder | None = None) -> None:
    """Tests and settings changes use this to swap the process-wide embedder."""
    global _instance
    with _lock:
        _instance = instance
        if instance is not None:
            _status.update(provider=instance.name, detail="ok")
