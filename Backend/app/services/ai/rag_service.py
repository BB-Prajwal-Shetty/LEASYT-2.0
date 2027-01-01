from __future__ import annotations

import asyncio
import logging
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from app.core.ai_config import AISettings
from app.schemas.assistant import (
    AssistantHealthResponse,
    ConversationMessage,
    KnowledgeBaseHealth,
    OllamaHealth,
    SourceReference,
)
from app.services.ai.classification import DocumentClassification
from app.services.ai.embeddings import EmbeddingService
from app.services.ai.exceptions import AIDisabledError, OllamaModelUnavailableError
from app.services.ai.ollama_client import OllamaChatResult, OllamaClient
from app.services.ai.prompt_guard import (
    NO_EVIDENCE_ANSWER,
    build_rag_messages,
    normalize_user_input,
    validate_and_ground_answer,
    validate_conversation_history,
)
from app.services.ai.vector_store import SQLiteVectorStore, SearchResult

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class RAGTurnResult:
    answer: str
    sources: list[SourceReference]
    grounded: bool
    model: str | None
    status: Literal["ok", "no_evidence"]


class RAGService:
    """Orchestrates customer-safe retrieval and grounded local Qwen3 generation."""

    def __init__(
        self,
        settings: AISettings,
        ollama_client: OllamaClient,
        embedding_service: EmbeddingService,
        vector_store: SQLiteVectorStore,
    ) -> None:
        self._settings = settings
        self._ollama = ollama_client
        self._embeddings = embedding_service
        self._store = vector_store

    def _to_source_references(self, chunks: Sequence[SearchResult]) -> list[SourceReference]:
        seen: set[tuple[str, int, str | None]] = set()
        refs: list[SourceReference] = []
        for chunk in chunks:
            if chunk.classification != DocumentClassification.CUSTOMER_SAFE:
                continue
            key = (chunk.filename, chunk.page_number, chunk.section)
            if key in seen:
                continue
            seen.add(key)
            refs.append(
                SourceReference(
                    document=chunk.filename,
                    page=chunk.page_number,
                    section=chunk.section,
                    score=chunk.score,
                )
            )
        return refs

    async def _generate_with_controlled_fallback(
        self,
        *,
        prompt_messages: list[dict[str, str]],
        model_tier: Literal["standard", "complex"],
    ) -> OllamaChatResult:
        primary_model = self._ollama.select_model(model_tier)
        try:
            return await self._ollama.chat(
                prompt_messages,
                model=primary_model,
                disable_thinking=not self._settings.AI_THINKING_ENABLED,
            )
        except OllamaModelUnavailableError:
            fallback_model = self._ollama.select_model("fallback")
            if (
                not self._settings.AI_ENABLE_CHAT_FALLBACK
                or not fallback_model
                or fallback_model == primary_model
            ):
                raise
            logger.warning(
                "Primary chat model '%s' unavailable; falling back to '%s'.",
                primary_model,
                fallback_model,
            )
            return await self._ollama.chat(
                prompt_messages,
                model=fallback_model,
                disable_thinking=not self._settings.AI_THINKING_ENABLED,
            )

    async def answer_turn(
        self,
        *,
        message: str,
        history: Sequence[ConversationMessage] = (),
        model_tier: Literal["standard", "complex"] = "standard",
    ) -> RAGTurnResult:
        if not self._settings.AI_ENABLED:
            raise AIDisabledError()

        normalized_query = normalize_user_input(
            message,
            self._settings.AI_MAX_INPUT_LENGTH,
        )
        validated_history = validate_conversation_history(history, self._settings)

        # Avoid failing on Ollama embeddings when no customer-safe documents are indexed yet.
        if hasattr(self._store, "get_collection_stats"):
            kb_stats = await asyncio.to_thread(
                self._store.get_collection_stats,
                DocumentClassification.CUSTOMER_SAFE,
            )
            if kb_stats.error is None and kb_stats.chunk_count == 0:
                return RAGTurnResult(
                    answer=NO_EVIDENCE_ANSWER,
                    sources=[],
                    grounded=False,
                    model=None,
                    status="no_evidence",
                )

        query_vector = await self._embeddings.embed_query(normalized_query)

        retrieved = await asyncio.to_thread(
            self._store.search_customer_safe,
            query_vector,
            top_k=self._settings.AI_RAG_TOP_K,
            min_score=self._settings.AI_RAG_SIMILARITY_THRESHOLD,
            embedding_model=self._embeddings.model_name,
        )

        customer_safe_chunks = [
            c for c in retrieved if c.classification == DocumentClassification.CUSTOMER_SAFE
        ]

        if not customer_safe_chunks:
            return RAGTurnResult(
                answer=NO_EVIDENCE_ANSWER,
                sources=[],
                grounded=False,
                model=None,
                status="no_evidence",
            )

        prompt_messages = build_rag_messages(
            user_message=normalized_query,
            history=validated_history,
            evidence_chunks=customer_safe_chunks,
            max_evidence_chars=self._settings.AI_MAX_EVIDENCE_CHARS,
        )

        chat_result = await self._generate_with_controlled_fallback(
            prompt_messages=prompt_messages,
            model_tier=model_tier,
        )

        grounding = validate_and_ground_answer(chat_result.content, customer_safe_chunks)
        if not grounding.grounded:
            logger.info(
                "Assistant answer rejected by grounding validator (%s).",
                grounding.rejection_reason,
            )
            return RAGTurnResult(
                answer=grounding.answer,
                sources=[],
                grounded=False,
                model=chat_result.model,
                status="no_evidence",
            )

        sources = self._to_source_references(grounding.verified_chunks)
        return RAGTurnResult(
            answer=grounding.answer,
            sources=sources,
            grounded=True,
            model=chat_result.model,
            status="ok",
        )

    async def get_health_status(self) -> AssistantHealthResponse:
        kb_stats = await asyncio.to_thread(
            self._store.get_collection_stats,
            DocumentClassification.CUSTOMER_SAFE,
        )
        kb_health = KnowledgeBaseHealth(
            ready=kb_stats.ready,
            collection=kb_stats.collection,
            document_count=kb_stats.document_count,
            chunk_count=kb_stats.chunk_count,
            embedding_model=kb_stats.embedding_model,
            error=kb_stats.error,
        )

        if not self._settings.AI_ENABLED:
            return AssistantHealthResponse(
                status="disabled",
                ai_enabled=False,
                ready=False,
                ollama=OllamaHealth(
                    reachable=False,
                    chat_model_available=False,
                    complex_model_available=False,
                    embedding_model_available=False,
                    error="AI assistant is disabled by configuration.",
                ),
                knowledge_base=kb_health,
            )

        ollama_status = await self._ollama.check_health()
        ollama_health = OllamaHealth(
            reachable=ollama_status.reachable,
            chat_model_available=ollama_status.chat_model_available,
            complex_model_available=ollama_status.complex_model_available,
            embedding_model_available=ollama_status.embedding_model_available,
            error=ollama_status.error,
        )

        is_ready = (
            ollama_status.reachable
            and ollama_status.chat_model_available
            and ollama_status.embedding_model_available
            and kb_stats.ready
        )
        overall_status: Literal["healthy", "degraded", "disabled"] = (
            "healthy" if is_ready else "degraded"
        )

        return AssistantHealthResponse(
            status=overall_status,
            ai_enabled=True,
            ready=is_ready,
            ollama=ollama_health,
            knowledge_base=kb_health,
        )