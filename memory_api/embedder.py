"""
Embedding backends for the memory service.
"""

from __future__ import annotations

import asyncio
from functools import partial
from typing import Protocol, Sequence

import numpy as np
from openai import AsyncOpenAI

try:
    from sentence_transformers import SentenceTransformer
except ImportError:  # pragma: no cover - optional dependency
    SentenceTransformer = None  # type: ignore[assignment]


class EmbeddingBackend(Protocol):
    async def embed_text(self, text: str) -> list[float]:
        ...

    async def embed_batch(self, texts: Sequence[str]) -> list[list[float]]:
        ...

    @property
    def embedding_dimension(self) -> int:
        ...


class SentenceTransformerEmbeddingService:
    """
    Thin wrapper around a transformer model that provides async embedding helpers.
    """

    def __init__(self, model_name: str) -> None:
        if SentenceTransformer is None:
            raise RuntimeError(
                "sentence-transformers is not installed. "
                "Install it with `pip install sentence-transformers` "
                "or switch EMBEDDING_PROVIDER=openai."
            )
        self.model = SentenceTransformer(model_name, device="cpu")
        self.dimension = int(self.model.get_sentence_embedding_dimension())

    async def embed_text(self, text: str) -> list[float]:
        return (await self.embed_batch([text]))[0]

    async def embed_batch(self, texts: Sequence[str]) -> list[list[float]]:
        loop = asyncio.get_running_loop()
        encode = partial(
            self.model.encode,
            texts,
            batch_size=16,
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        vectors = await loop.run_in_executor(None, encode)
        if isinstance(vectors, np.ndarray):
            return vectors.astype(float).tolist()
        return [np.asarray(vec, dtype=float).tolist() for vec in vectors]

    @property
    def embedding_dimension(self) -> int:
        return self.dimension


class OpenAIEmbeddingService:
    """
    Embedding backend powered by OpenAI's hosted models.
    """

    def __init__(self, *, api_key: str, model: str, dimension: int) -> None:
        if not api_key:
            raise ValueError("OpenAI API key is required for EMBEDDING_PROVIDER=openai")
        self.client = AsyncOpenAI(api_key=api_key)
        self.model = model
        self._dimension = dimension

    async def embed_text(self, text: str) -> list[float]:
        return (await self.embed_batch([text]))[0]

    async def embed_batch(self, texts: Sequence[str]) -> list[list[float]]:
        response = await self.client.embeddings.create(
            model=self.model,
            input=list(texts),
        )
        return [list(map(float, item.embedding)) for item in response.data]

    @property
    def embedding_dimension(self) -> int:
        return self._dimension
