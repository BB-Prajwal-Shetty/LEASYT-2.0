from app.services.ai.classification import (
    CUSTOMER_ALLOWED_CLASSIFICATIONS,
    DocumentClassification,
    assert_customer_safe,
    is_customer_safe,
    parse_classification,
)
from app.services.ai.embeddings import EmbeddingService
from app.services.ai.exceptions import (
    AIDisabledError,
    AIServiceError,
    EmbeddingValidationError,
    InvalidClassificationError,
    OllamaConnectionError,
    OllamaModelUnavailableError,
    OllamaResponseError,
    OllamaTimeoutError,
    PDFIngestionError,
    RateLimitExceededError,
    VectorStoreCorruptedError,
    VectorStoreError,
)
from app.services.ai.ollama_client import OllamaChatResult, OllamaClient, OllamaHealthStatus
from app.services.ai.pdf_ingestion import IngestionSummary, PDFIngestionPipeline
from app.services.ai.rag_service import RAGService, RAGTurnResult
from app.services.ai.vector_store import SQLiteVectorStore

__all__ = [
    "AIDisabledError",
    "AIServiceError",
    "CUSTOMER_ALLOWED_CLASSIFICATIONS",
    "DocumentClassification",
    "EmbeddingService",
    "EmbeddingValidationError",
    "IngestionSummary",
    "InvalidClassificationError",
    "OllamaChatResult",
    "OllamaClient",
    "OllamaConnectionError",
    "OllamaHealthStatus",
    "OllamaModelUnavailableError",
    "OllamaResponseError",
    "OllamaTimeoutError",
    "PDFIngestionError",
    "PDFIngestionPipeline",
    "RAGService",
    "RAGTurnResult",
    "RateLimitExceededError",
    "SQLiteVectorStore",
    "VectorStoreCorruptedError",
    "VectorStoreError",
    "assert_customer_safe",
    "is_customer_safe",
    "parse_classification",
]
