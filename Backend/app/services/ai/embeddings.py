from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import numpy as np

from app.core.ai_config import AISettings
from app.services.ai.exceptions import EmbeddingValidationError
from app.services.ai.ollama_client import OllamaClient

MAX_EMBEDDING_DIM = 16384


class EmbeddingService:
    """Generates, validates, and L2-normalizes local embeddings for documents and queries."""

    def __init__(self, settings: AISettings, ollama_client: OllamaClient) -> None:
        self._settings = settings
        self._ollama = ollama_client

    @property
    def model_name(self) -> str:
        return self._settings.AI_EMBEDDING_MODEL

    def _format_input(self, text: str, *, is_query: bool) -> str:
        cleaned = text.strip()
        if not cleaned:
            raise EmbeddingValidationError("Cannot generate embedding for empty text.")

        if (
            self._settings.AI_EMBEDDING_USE_TASK_PREFIXES
            and self.model_name.lower().startswith("nomic-embed-text")
        ):
            prefix = "search_query: " if is_query else "search_document: "
            return f"{prefix}{cleaned}"
        return cleaned

    def _validate_and_normalize(
        self,
        raw_vectors: Any,
        *,
        expected_count: int,
        expected_dim: int | None = None,
    ) -> list[list[float]]:
        if not isinstance(raw_vectors, list) or len(raw_vectors) != expected_count:
            raise EmbeddingValidationError(
                detail=(
                    f"Expected {expected_count} embedding vectors, received "
                    f"{len(raw_vectors) if isinstance(raw_vectors, list) else type(raw_vectors).__name__}"
                )
            )

        normalized_vectors: list[list[float]] = []
        reference_dim = expected_dim

        for index, vec in enumerate(raw_vectors):
            if not isinstance(vec, list) or not vec:
                raise EmbeddingValidationError(
                    detail=f"Embedding at index {index} is empty or not a list"
                )

            try:
                # Compute in float64 first to avoid float32 norm overflow on extreme values
                arr64 = np.asarray(vec, dtype=np.float64)
            except (TypeError, ValueError) as exc:
                raise EmbeddingValidationError(
                    detail=f"Embedding at index {index} contains non-numeric values"
                ) from exc

            if arr64.ndim != 1 or arr64.size == 0 or arr64.size > MAX_EMBEDDING_DIM:
                raise EmbeddingValidationError(
                    detail=f"Embedding at index {index} has invalid shape or dimension {arr64.size}"
                )

            if not np.all(np.isfinite(arr64)):
                raise EmbeddingValidationError(
                    detail=f"Embedding at index {index} contains NaN or Inf values"
                )

            if reference_dim is None:
                reference_dim = int(arr64.size)
            elif int(arr64.size) != reference_dim:
                raise EmbeddingValidationError(
                    detail=(
                        f"Embedding dimension mismatch at index {index}: "
                        f"expected {reference_dim}, got {arr64.size}"
                    )
                )

            norm = float(np.linalg.norm(arr64))
            if norm <= 0.0 or not np.isfinite(norm):
                raise EmbeddingValidationError(
                    detail=f"Embedding at index {index} has invalid L2 norm"
                )

            unit_arr = (arr64 / norm).astype(np.float32)
            if not np.all(np.isfinite(unit_arr)):
                raise EmbeddingValidationError(
                    detail=f"Normalized embedding at index {index} contains non-finite values"
                )

            normalized_vectors.append(unit_arr.tolist())

        return normalized_vectors

    async def embed_documents(
        self,
        texts: Sequence[str],
        *,
        expected_dim: int | None = None,
    ) -> list[list[float]]:
        if not texts:
            return []

        formatted = [self._format_input(t, is_query=False) for t in texts]
        raw_vectors = await self._ollama.embed(formatted, model=self.model_name)
        return self._validate_and_normalize(
            raw_vectors,
            expected_count=len(formatted),
            expected_dim=expected_dim,
        )

    async def embed_query(
        self,
        query: str,
        *,
        expected_dim: int | None = None,
    ) -> list[float]:
        formatted = [self._format_input(query, is_query=True)]
        raw_vectors = await self._ollama.embed(formatted, model=self.model_name)
        vectors = self._validate_and_normalize(
            raw_vectors,
            expected_count=1,
            expected_dim=expected_dim,
        )
        return vectors[0]