from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator

from app.services.ai.intent_classifier import AssistantIntent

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


class CatalogueProductImageResponse(BaseModel):
    """Customer-safe product image details."""

    model_config = ConfigDict(extra="forbid")

    image_url: str
    alt_text: str | None = None
    display_order: int = Field(..., ge=0)
    is_primary: bool


class CatalogueProductAttributeResponse(BaseModel):
    """Customer-safe product attribute pair."""

    model_config = ConfigDict(extra="forbid")

    name: str
    value: str


class CatalogueProductResponse(BaseModel):
    """Customer-safe catalogue product summary returned by Jinjurli."""

    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    slug: str
    description: str | None = None
    daily_rental_price: Decimal
    security_deposit: Decimal
    category_name: str
    category_slug: str
    images: list[CatalogueProductImageResponse] = Field(default_factory=list)
    attributes: list[CatalogueProductAttributeResponse] = Field(default_factory=list)
    available_quantity: int = Field(..., ge=0)

    @field_serializer("daily_rental_price", "security_deposit", when_used="json")
    @classmethod
    def serialize_monetary_decimal(cls, value: Decimal) -> str:
        return format(value, "f")


class AssistantTurnResponse(BaseModel):
    """Structured RAG and catalogue response for Jinjurli."""

    model_config = ConfigDict(extra="forbid")

    answer: str
    sources: list[SourceReference] = Field(default_factory=list)
    products: list[CatalogueProductResponse] = Field(default_factory=list)
    grounded: bool
    model: str | None = None
    intent: AssistantIntent | None = None
    status: Literal["ok", "no_evidence", "clarification", "no_results"]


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