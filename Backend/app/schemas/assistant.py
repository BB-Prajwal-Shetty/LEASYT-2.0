from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

ChatRole = Literal["user", "assistant"]
ModelTier = Literal["standard", "complex"]


class ConversationMessage(BaseModel):
    """Single bounded conversation turn; system messages from clients are forbidden."""

    model_config = ConfigDict(extra="forbid")

    role: ChatRole
    content: str = Field(..., min_length=1, max_length=8000)

    @field_validator("content")
    @classmethod
    def validate_non_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Conversation message content must not be blank")
        return cleaned


class AssistantTurnRequest(BaseModel):
    """Incoming customer question and bounded multi-turn history."""

    model_config = ConfigDict(extra="forbid")

    message: str = Field(..., min_length=1, max_length=8000)
    history: list[ConversationMessage] = Field(default_factory=list, max_length=50)
    model_tier: ModelTier = "standard"

    @field_validator("message")
    @classmethod
    def validate_message(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Message must not be blank")
        return cleaned


class SourceReference(BaseModel):
    """Customer-safe document citation derived strictly from retrieved chunks."""

    model_config = ConfigDict(extra="forbid")

    document: str
    page: int = Field(..., ge=1)
    section: str | None = None
    score: float = Field(..., ge=0.0, le=1.0)


class AssistantTurnResponse(BaseModel):
    """Structured RAG response for Jinjurli."""

    model_config = ConfigDict(extra="forbid")

    answer: str
    sources: list[SourceReference] = Field(default_factory=list)
    grounded: bool
    model: str | None = None
    status: Literal["ok", "no_evidence"]


class OllamaHealth(BaseModel):
    """Local Ollama connectivity and model readiness summary."""

    model_config = ConfigDict(extra="forbid")

    reachable: bool
    chat_model_available: bool
    complex_model_available: bool
    embedding_model_available: bool
    error: str | None = None


class KnowledgeBaseHealth(BaseModel):
    """Customer-safe knowledge base readiness summary."""

    model_config = ConfigDict(extra="forbid")

    ready: bool
    collection: str
    document_count: int = Field(..., ge=0)
    chunk_count: int = Field(..., ge=0)
    embedding_model: str | None = None
    error: str | None = None


class AssistantHealthResponse(BaseModel):
    """Combined assistant health and readiness response."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["healthy", "degraded", "disabled"]
    ai_enabled: bool
    ready: bool
    ollama: OllamaHealth
    knowledge_base: KnowledgeBaseHealth