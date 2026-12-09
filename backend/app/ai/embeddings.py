"""Interchangeable embedding provider abstraction and persistence service."""

from __future__ import annotations

import hashlib
import math
from abc import ABC, abstractmethod

import httpx

from app.core.errors import EchoError


class EmbeddingProvider(ABC):
    """Abstract embedding provider so RAG never depends on a single vendor."""

    @property
    @abstractmethod
    def model_name(self) -> str:
        """Identifier of the embedding model."""

    @property
    @abstractmethod
    def dimensions(self) -> int:
        """Vector dimensionality."""

    @abstractmethod
    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Generate normalized embedding vectors for a batch of texts."""


class DeterministicLocalEmbeddingProvider(EmbeddingProvider):
    """Deterministic n-gram/token hashed embedding provider for local dev & tests.

    Produces reproducible unit-length vectors without external API calls.
    """

    def __init__(self, dimensions: int = 1536, model: str = "local-hash-v1") -> None:
        self._dimensions = dimensions
        self._model = model

    @property
    def model_name(self) -> str:
        return self._model

    @property
    def dimensions(self) -> int:
        return self._dimensions

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for text in texts:
            vec = [0.0] * self._dimensions
            tokens = [t.strip(".,!?:;\"'()[]{}").lower() for t in text.split()]
            tokens = [t for t in tokens if t]
            if not tokens:
                vec[0] = 1.0
                vectors.append(vec)
                continue

            # Unigrams + bigrams for stronger lexical-semantic locality
            features = list(tokens) + [
                f"{tokens[i]}_{tokens[i + 1]}" for i in range(len(tokens) - 1)
            ]
            for feat in features:
                digest = hashlib.sha256(feat.encode("utf-8")).digest()
                idx = int.from_bytes(digest[:4], "big") % self._dimensions
                sign = 1.0 if (digest[4] & 1) == 0 else -1.0
                vec[idx] += sign

            norm = math.sqrt(sum(v * v for v in vec))
            if norm > 0:
                vec = [v / norm for v in vec]
            vectors.append(vec)
        return vectors


class OpenAIEmbeddingProvider(EmbeddingProvider):
    """OpenAI-compatible /v1/embeddings provider."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str = "text-embedding-3-small",
        dimensions: int = 1536,
        base_url: str = "https://api.openai.com/v1",
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._dimensions = dimensions
        self._base_url = base_url.rstrip("/")
        self._transport = transport

    @property
    def model_name(self) -> str:
        return self._model

    @property
    def dimensions(self) -> int:
        return self._dimensions

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        if not self._api_key:
            raise EchoError(
                code="EMBEDDING_API_KEY_MISSING",
                message="API key is required for OpenAIEmbeddingProvider.",
                status_code=500,
            )
        with httpx.Client(
            timeout=20.0,
            transport=self._transport,
            headers={"Authorization": f"Bearer {self._api_key}"},
        ) as client:
            resp = client.post(
                f"{self._base_url}/embeddings",
                json={"model": self._model, "input": texts},
            )
        if resp.status_code >= 400:
            raise EchoError(
                code="EMBEDDING_PROVIDER_ERROR",
                message=f"Embedding provider returned HTTP {resp.status_code}.",
                status_code=502,
            )
        data = resp.json().get("data", [])
        data_sorted = sorted(data, key=lambda item: item.get("index", 0))
        return [list(item["embedding"]) for item in data_sorted]
