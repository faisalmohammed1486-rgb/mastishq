"""Modular embedding generation providers for semantic memory retrieval."""

import hashlib
import logging
import math
import re
from typing import Protocol

import httpx

from app.core.config import Settings

logger = logging.getLogger(__name__)
TOKEN_PATTERN = re.compile(r"[a-z0-9]+")


class EmbeddingProvider(Protocol):
    """Protocol implemented by all text embedding backends."""

    @property
    def dimension(self) -> int:
        """Vector dimensionality produced by this provider."""
        ...

    def embed_text(self, text: str) -> list[float]:
        """Generate a normalized dense vector for a single string."""
        ...

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        """Generate normalized dense vectors for multiple strings."""
        ...


class DeterministicHashEmbeddingProvider:
    """Offline-capable feature-hashing embedding provider.

    Projects word unigrams, bigrams, and character trigrams into a normalized
    dense vector so semantic similarity works reliably in tests and offline macOS
    environments without requiring large model downloads.
    """

    def __init__(self, dimension: int = 384) -> None:
        self._dimension = dimension

    @property
    def dimension(self) -> int:
        return self._dimension

    def embed_text(self, text: str) -> list[float]:
        vector = [0.0] * self._dimension
        tokens = TOKEN_PATTERN.findall(text.lower())
        if not tokens:
            return vector

        features: list[tuple[str, float]] = []
        for token in tokens:
            features.append((f"w:{token}", 1.5))
            if len(token) >= 3:
                for idx in range(len(token) - 2):
                    features.append((f"c:{token[idx : idx + 3]}", 0.5))
        for idx in range(len(tokens) - 1):
            features.append((f"b:{tokens[idx]}_{tokens[idx + 1]}", 1.2))

        for feature, weight in features:
            digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
            bucket = int.from_bytes(digest[:4], "little") % self._dimension
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            vector[bucket] += sign * weight

        norm = math.sqrt(sum(val * val for val in vector))
        if norm == 0.0:
            return vector
        return [val / norm for val in vector]

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        return [self.embed_text(text) for text in texts]


class OpenAICompatibleEmbeddingProvider:
    """HTTP embedding provider calling an OpenAI-compatible /embeddings endpoint."""

    def __init__(
        self,
        *,
        api_url: str,
        api_key: str,
        model: str,
        dimension: int = 384,
        fallback: EmbeddingProvider | None = None,
    ) -> None:
        self._api_url = api_url.rstrip("/")
        self._api_key = api_key
        self._model = model
        self._dimension = dimension
        self._fallback = fallback or DeterministicHashEmbeddingProvider(dimension=dimension)

    @property
    def dimension(self) -> int:
        return self._dimension

    def embed_text(self, text: str) -> list[float]:
        return self.embed_batch([text])[0]

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        try:
            headers = {"Content-Type": "application/json"}
            if self._api_key:
                headers["Authorization"] = f"Bearer {self._api_key}"
            with httpx.Client(timeout=10.0) as client:
                response = client.post(
                    f"{self._api_url}/embeddings",
                    headers=headers,
                    json={"model": self._model, "input": texts},
                )
                response.raise_for_status()
                data = response.json()["data"]
                ordered = sorted(data, key=lambda item: item["index"])
                return [item["embedding"] for item in ordered]
        except Exception as exc:
            logger.warning("External embedding provider unavailable, using fallback: %s", exc)
            return self._fallback.embed_batch(texts)


def create_embedding_provider(settings: Settings) -> EmbeddingProvider:
    """Instantiate the configured embedding provider."""
    hash_provider = DeterministicHashEmbeddingProvider(dimension=settings.embedding_dimension)
    if settings.embedding_provider == "openai_compatible" and settings.embedding_api_url.strip():
        return OpenAICompatibleEmbeddingProvider(
            api_url=settings.embedding_api_url,
            api_key=settings.embedding_api_key,
            model=settings.embedding_model,
            dimension=settings.embedding_dimension,
            fallback=hash_provider,
        )
    return hash_provider
