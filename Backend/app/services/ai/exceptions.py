from __future__ import annotations


class AIServiceError(Exception):
    """Base exception for AI, embedding, ingestion, and RAG errors."""

    def __init__(
        self,
        user_message: str,
        *,
        error_code: str = "ai_service_error",
        detail: str | None = None,
    ) -> None:
        super().__init__(detail or user_message)
        self.user_message = user_message
        self.error_code = error_code


class AIDisabledError(AIServiceError):
    def __init__(self, user_message: str = "Assistant service is currently disabled.") -> None:
        super().__init__(user_message, error_code="ai_disabled")


class OllamaConnectionError(AIServiceError):
    def __init__(
        self,
        user_message: str = "Assistant inference service is currently unavailable.",
        *,
        detail: str | None = None,
    ) -> None:
        super().__init__(user_message, error_code="ollama_unavailable", detail=detail)


class OllamaTimeoutError(AIServiceError):
    def __init__(
        self,
        user_message: str = "Assistant request timed out. Please try again.",
        *,
        detail: str | None = None,
    ) -> None:
        super().__init__(user_message, error_code="ollama_timeout", detail=detail)


class OllamaModelUnavailableError(AIServiceError):
    def __init__(
        self,
        user_message: str = "Required local AI model is not available.",
        *,
        detail: str | None = None,
    ) -> None:
        super().__init__(user_message, error_code="model_unavailable", detail=detail)


class OllamaResponseError(AIServiceError):
    def __init__(
        self,
        user_message: str = "Assistant returned an invalid response.",
        *,
        detail: str | None = None,
    ) -> None:
        super().__init__(user_message, error_code="ollama_bad_response", detail=detail)


class EmbeddingValidationError(AIServiceError):
    def __init__(
        self,
        user_message: str = "Unable to process knowledge-base embeddings.",
        *,
        detail: str | None = None,
    ) -> None:
        super().__init__(user_message, error_code="embedding_invalid", detail=detail)


class InvalidClassificationError(AIServiceError):
    def __init__(
        self,
        user_message: str = "Document classification is missing or invalid.",
        *,
        detail: str | None = None,
    ) -> None:
        super().__init__(user_message, error_code="invalid_classification", detail=detail)


class PDFIngestionError(AIServiceError):
    def __init__(
        self,
        user_message: str = "Failed to ingest PDF document.",
        *,
        detail: str | None = None,
    ) -> None:
        super().__init__(user_message, error_code="pdf_ingestion_error", detail=detail)


class VectorStoreError(AIServiceError):
    def __init__(
        self,
        user_message: str = "Knowledge base storage error.",
        *,
        detail: str | None = None,
    ) -> None:
        super().__init__(user_message, error_code="vector_store_error", detail=detail)


class VectorStoreCorruptedError(VectorStoreError):
    def __init__(
        self,
        user_message: str = "Knowledge base index is unavailable or corrupted.",
        *,
        detail: str | None = None,
    ) -> None:
        super().__init__(user_message, detail=detail)
        self.error_code = "vector_store_corrupted"


class RateLimitExceededError(AIServiceError):
    def __init__(
        self,
        user_message: str = "Too many requests. Please wait before retrying.",
        *,
        retry_after_seconds: int = 60,
    ) -> None:
        super().__init__(user_message, error_code="rate_limit_exceeded")
        self.retry_after_seconds = retry_after_seconds
