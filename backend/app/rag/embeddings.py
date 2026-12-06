"""Embedding providers.

* OpenAIEmbedder  - production quality semantic embeddings.
* LocalHashEmbedder - deterministic feature-hashing embedder (unigrams + bigrams).
  It is lexical rather than truly semantic; it exists so the automated tests and
  offline development run without network access or an API key.
"""

import hashlib
import logging
from functools import lru_cache
from typing import Protocol

import numpy as np
from openai import AsyncOpenAI, OpenAIError

from app.core.config import get_settings
from app.core.errors import AIServiceError
from app.rag.text import tokenize

logger = logging.getLogger(__name__)


class Embedder(Protocol):
    model_name: str

    async def embed(self, texts: list[str]) -> list[list[float]]: ...


def _normalise(vec: np.ndarray) -> np.ndarray:
    norm = np.linalg.norm(vec)
    return vec / norm if norm > 0 else vec


class OpenAIEmbedder:
    def __init__(self, api_key: str, model: str, timeout: float):
        if not api_key:
            raise AIServiceError("The embedding service is not configured (missing OPENAI_API_KEY).")
        self.model_name = model
        self._client = AsyncOpenAI(api_key=api_key, timeout=timeout, max_retries=2)

    async def embed(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        try:
            for start in range(0, len(texts), 100):
                batch = texts[start : start + 100]
                response = await self._client.embeddings.create(model=self.model_name, input=batch)
                vectors.extend(item.embedding for item in response.data)
        except OpenAIError as exc:
            logger.error("Embedding request failed: %s", type(exc).__name__)
            raise AIServiceError(
                "The embedding service is temporarily unavailable. Please try again shortly."
            ) from exc
        return [_normalise(np.asarray(v, dtype=np.float32)).tolist() for v in vectors]


class LocalHashEmbedder:
    def __init__(self, dim: int = 768):
        self.dim = dim
        self.model_name = f"local-hash-{dim}"

    def _embed_one(self, text: str) -> list[float]:
        vec = np.zeros(self.dim, dtype=np.float32)
        tokens = tokenize(text)
        features = tokens + [f"{a}_{b}" for a, b in zip(tokens, tokens[1:], strict=False)]
        for feature in features:
            digest = hashlib.blake2b(feature.encode(), digest_size=8).digest()
            # Unsigned hashing: similarity is then a (collision-tolerant) lexical overlap, never negative.
            vec[int.from_bytes(digest[:4], "little") % self.dim] += 1.0
        return _normalise(np.sqrt(vec)).tolist()  # sublinear term frequency

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_one(t) for t in texts]


@lru_cache
def _cached_embedder(provider: str, api_key: str, model: str, timeout: float) -> Embedder:
    if provider == "local":
        return LocalHashEmbedder()
    if not api_key:
        logger.warning("OPENAI_API_KEY is not set; using the local hashing embedder")
        return LocalHashEmbedder()
    return OpenAIEmbedder(api_key=api_key, model=model, timeout=timeout)


def get_embedder() -> Embedder:
    s = get_settings()
    return _cached_embedder(s.embedding_provider, s.openai_api_key, s.openai_embedding_model, s.llm_timeout_seconds)


def embedding_input(document_name: str, text: str) -> str:
    """Prefix chunk text with its document title; improves retrieval for titled topics."""
    title = document_name.rsplit(".", 1)[0].replace("_", " ").replace("-", " ")
    return f"{title}\n{text}"
