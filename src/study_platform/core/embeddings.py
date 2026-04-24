"""Embedding and reranker providers behind a minimal interface."""

from __future__ import annotations

from abc import ABC, abstractmethod

from study_platform.config import get_settings


class EmbeddingProvider(ABC):
    dim: int

    @abstractmethod
    def embed(self, texts: list[str], input_type: str = "document") -> list[list[float]]:
        """Return an embedding per input text."""


class RerankProvider(ABC):
    @abstractmethod
    def rerank(self, query: str, documents: list[str], top_k: int) -> list[tuple[int, float]]:
        """Return [(original_index, score)] sorted best first, length <= top_k."""


class VoyageEmbeddings(EmbeddingProvider):
    def __init__(self) -> None:
        import voyageai  # local import to keep startup light

        settings = get_settings()
        if not settings.voyage_api_key:
            raise RuntimeError("VOYAGE_API_KEY is not set")
        self._client = voyageai.Client(api_key=settings.voyage_api_key)
        self._model = settings.voyage_embed_model
        self.dim = settings.embedding_dim

    def embed(self, texts: list[str], input_type: str = "document") -> list[list[float]]:
        if not texts:
            return []
        # voyageai expects "document" or "query"
        result = self._client.embed(texts, model=self._model, input_type=input_type)
        return result.embeddings


class VoyageReranker(RerankProvider):
    def __init__(self) -> None:
        import voyageai

        settings = get_settings()
        if not settings.voyage_api_key:
            raise RuntimeError("VOYAGE_API_KEY is not set")
        self._client = voyageai.Client(api_key=settings.voyage_api_key)
        self._model = settings.voyage_rerank_model

    def rerank(self, query: str, documents: list[str], top_k: int) -> list[tuple[int, float]]:
        if not documents:
            return []
        result = self._client.rerank(query=query, documents=documents, model=self._model, top_k=top_k)
        return [(r.index, r.relevance_score) for r in result.results]


def get_embedding_provider() -> EmbeddingProvider:
    settings = get_settings()
    if settings.embedding_provider == "voyage":
        return VoyageEmbeddings()
    raise NotImplementedError(f"Unsupported embedding provider: {settings.embedding_provider}")


def get_reranker() -> RerankProvider | None:
    settings = get_settings()
    if settings.embedding_provider == "voyage" and settings.voyage_api_key:
        return VoyageReranker()
    return None
