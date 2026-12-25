from __future__ import annotations

import ipaddress
import re
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_COLLECTION_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")


class AISettings(BaseSettings):
    """Validated configuration for local Ollama inference and RAG."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    AI_ENABLED: bool = True
    OLLAMA_BASE_URL: str = "http://localhost:11434"

    # Installed local chat & embedding models
    AI_CHAT_MODEL: str = "qwen3:4b"
    AI_COMPLEX_CHAT_MODEL: str = "qwen3:8b"
    AI_FALLBACK_CHAT_MODEL: str = "qwen2.5:1.5b"
    AI_ENABLE_CHAT_FALLBACK: bool = True
    AI_EMBEDDING_MODEL: str = "nomic-embed-text"
    AI_EMBEDDING_USE_TASK_PREFIXES: bool = True

    # Qwen3 reasoning control & conservative CPU/iGPU runtime limits (16 GB RAM)
    AI_THINKING_ENABLED: bool = False
    AI_REQUEST_TIMEOUT_SECONDS: float = Field(default=45.0, gt=0.0, le=300.0)
    AI_HEALTH_TIMEOUT_SECONDS: float = Field(default=5.0, gt=0.0, le=60.0)
    AI_OLLAMA_NUM_CTX: int = Field(default=4096, ge=512, le=16384)
    AI_MAX_RESPONSE_TOKENS: int = Field(default=512, ge=32, le=2048)
    AI_OLLAMA_TEMPERATURE: float = Field(default=0.2, ge=0.0, le=1.0)
    AI_OLLAMA_KEEP_ALIVE: str = "5m"

    # Input & bounded conversation history limits
    AI_MAX_INPUT_LENGTH: int = Field(default=1000, ge=50, le=8000)
    AI_MAX_HISTORY_MESSAGES: int = Field(default=10, ge=0, le=50)
    AI_MAX_HISTORY_MESSAGE_LENGTH: int = Field(default=1500, ge=50, le=8000)
    AI_MAX_HISTORY_TOTAL_CHARS: int = Field(default=8000, ge=200, le=32000)
    AI_MAX_REQUEST_BODY_BYTES: int = Field(default=32768, ge=1024, le=262144)

    # Chunking, ingestion, and retrieval configuration
    AI_RAG_TOP_K: int = Field(default=4, ge=1, le=20)
    AI_RAG_SIMILARITY_THRESHOLD: float = Field(default=0.35, ge=0.0, le=1.0)
    AI_CHUNK_SIZE: int = Field(default=700, ge=150, le=4000)
    AI_CHUNK_OVERLAP: int = Field(default=120, ge=0, le=1000)
    AI_MAX_EVIDENCE_CHARS: int = Field(default=4500, ge=500, le=16000)
    AI_MAX_PDF_FILE_BYTES: int = Field(default=25 * 1024 * 1024, ge=1024, le=100 * 1024 * 1024)
    AI_MAX_PDF_PAGES: int = Field(default=300, ge=1, le=2000)

    # Local storage & isolated collection names
    AI_KB_DIR: str = "knowledge_base"
    AI_VECTOR_STORE_DIR: str = "data/vector_store"
    AI_CUSTOMER_COLLECTION_NAME: str = "customer_safe"
    AI_INTERNAL_BUSINESS_COLLECTION_NAME: str = "internal_business"
    AI_INTERNAL_TECH_COLLECTION_NAME: str = "internal_technical_security"

    # API rate limiting & proxy header trust controls
    AI_RATE_LIMIT_REQUESTS: int = Field(default=20, ge=1, le=1000)
    AI_RATE_LIMIT_WINDOW_SECONDS: int = Field(default=60, ge=1, le=3600)
    AI_RATE_LIMIT_MAX_CLIENTS: int = Field(default=10000, ge=10, le=100000)
    AI_TRUST_PROXY_HEADERS: bool = False
    AI_TRUSTED_PROXY_IPS: list[str] = Field(default_factory=lambda: ["127.0.0.1", "::1"])

    @field_validator("OLLAMA_BASE_URL")
    @classmethod
    def validate_ollama_url(cls, value: str) -> str:
        cleaned = value.strip().rstrip("/")
        if not (cleaned.startswith("http://") or cleaned.startswith("https://")):
            raise ValueError("OLLAMA_BASE_URL must start with http:// or https://")
        return cleaned

    @field_validator(
        "AI_CHAT_MODEL",
        "AI_COMPLEX_CHAT_MODEL",
        "AI_FALLBACK_CHAT_MODEL",
        "AI_EMBEDDING_MODEL",
    )
    @classmethod
    def validate_non_empty_model(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Model names must be non-empty")
        return cleaned

    @field_validator(
        "AI_CUSTOMER_COLLECTION_NAME",
        "AI_INTERNAL_BUSINESS_COLLECTION_NAME",
        "AI_INTERNAL_TECH_COLLECTION_NAME",
    )
    @classmethod
    def validate_collection_name(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not _COLLECTION_NAME_RE.fullmatch(cleaned):
            raise ValueError(
                "Collection names must match ^[a-z0-9][a-z0-9_-]{0,63}$ (no path separators)."
            )
        return cleaned

    @field_validator("AI_TRUSTED_PROXY_IPS")
    @classmethod
    def validate_trusted_proxy_ips(cls, values: list[str]) -> list[str]:
        validated: list[str] = []
        for item in values:
            cleaned = item.strip()
            if not cleaned:
                continue
            ipaddress.ip_address(cleaned)
            validated.append(cleaned)
        return validated

    @model_validator(mode="after")
    def validate_relationships(self) -> "AISettings":
        if self.AI_CHUNK_OVERLAP >= self.AI_CHUNK_SIZE:
            raise ValueError("AI_CHUNK_OVERLAP must be smaller than AI_CHUNK_SIZE")

        collection_names = {
            self.AI_CUSTOMER_COLLECTION_NAME,
            self.AI_INTERNAL_BUSINESS_COLLECTION_NAME,
            self.AI_INTERNAL_TECH_COLLECTION_NAME,
        }
        if len(collection_names) != 3:
            raise ValueError(
                "Collection names for customer_safe, internal_business, and "
                "internal_technical_security must be distinct"
            )
        return self

    def resolve_kb_dir(self) -> Path:
        return Path(self.AI_KB_DIR).resolve()

    def resolve_vector_store_dir(self) -> Path:
        return Path(self.AI_VECTOR_STORE_DIR).resolve()

    def select_chat_model(
        self,
        tier: Literal["standard", "complex", "fallback"] = "standard",
    ) -> str:
        if tier == "complex":
            return self.AI_COMPLEX_CHAT_MODEL
        if tier == "fallback":
            return self.AI_FALLBACK_CHAT_MODEL
        return self.AI_CHAT_MODEL


@lru_cache(maxsize=1)
def get_ai_settings() -> AISettings:
    """Return the cached AISettings singleton."""
    return AISettings()