from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from app.core.ai_config import AISettings
from app.core.config import get_settings
from app.core.assistant_rate_limit import rate_limit_assistant_requests
from app.schemas.assistant import (
    AssistantHealthResponse,
    AssistantTurnRequest,
    AssistantTurnResponse,
)
from app.services.ai.embeddings import EmbeddingService
from app.services.ai.exceptions import (
    AIDisabledError,
    AIServiceError,
    EmbeddingValidationError,
    OllamaConnectionError,
    OllamaModelUnavailableError,
    OllamaResponseError,
    OllamaTimeoutError,
    RateLimitExceededError,
    VectorStoreCorruptedError,
    VectorStoreError,
)
from app.services.ai.ollama_client import OllamaClient
from app.services.ai.rag_service import RAGService
from app.services.ai.vector_store import SQLiteVectorStore

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/assistant", tags=["Assistant"])


def get_ai_settings_dep() -> AISettings:
    """Resolve AISettings from the single cached application Settings instance."""
    return get_settings().ai


def get_rag_service(
    settings: AISettings = Depends(get_ai_settings_dep),
) -> RAGService:
    ollama_client = OllamaClient(settings)
    embedding_service = EmbeddingService(settings, ollama_client)
    vector_store = SQLiteVectorStore(settings)
    return RAGService(
        settings=settings,
        ollama_client=ollama_client,
        embedding_service=embedding_service,
        vector_store=vector_store,
    )


async def enforce_request_size_limit(
    request: Request,
    settings: AISettings = Depends(get_ai_settings_dep),
) -> None:
    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            length = int(content_length)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid Content-Length header.",
            ) from exc
        if length > settings.AI_MAX_REQUEST_BODY_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="Request payload exceeds maximum allowed size.",
            )

    body = await request.body()
    if len(body) > settings.AI_MAX_REQUEST_BODY_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Request payload exceeds maximum allowed size.",
        )


@router.post(
    "/turn",
    response_model=AssistantTurnResponse,
    summary="Handle a customer Jinjurli conversation turn with customer-safe RAG",
)
async def assistant_turn(
    payload: AssistantTurnRequest,
    _: None = Depends(enforce_request_size_limit),
    __: None = Depends(rate_limit_assistant_requests),
    rag_service: RAGService = Depends(get_rag_service),
) -> AssistantTurnResponse:
    try:
        result = await rag_service.answer_turn(
            message=payload.message,
            history=payload.history,
            model_tier=payload.model_tier,
        )
        return AssistantTurnResponse(
            answer=result.answer,
            sources=result.sources,
            grounded=result.grounded,
            model=result.model,
            status=result.status,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except AIDisabledError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=exc.user_message,
        ) from exc
    except RateLimitExceededError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=exc.user_message,
            headers={"Retry-After": str(exc.retry_after_seconds)},
        ) from exc
    except OllamaTimeoutError as exc:
        logger.warning("Assistant Ollama timeout: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail=exc.user_message,
        ) from exc
    except (
        OllamaConnectionError,
        OllamaModelUnavailableError,
        OllamaResponseError,
        EmbeddingValidationError,
        VectorStoreCorruptedError,
        VectorStoreError,
    ) as exc:
        logger.warning("Assistant dependency failure [%s]: %s", exc.error_code, exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=exc.user_message,
        ) from exc
    except AIServiceError as exc:
        logger.warning("Assistant service error [%s]: %s", exc.error_code, exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=exc.user_message,
        ) from exc
    except Exception:
        logger.exception("Unhandled error in /api/v1/assistant/turn")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred while processing the assistant request.",
        )


@router.get(
    "/health",
    response_model=AssistantHealthResponse,
    summary="Assistant health and readiness diagnostics",
)
async def assistant_health(
    rag_service: RAGService = Depends(get_rag_service),
) -> AssistantHealthResponse:
    return await rag_service.get_health_status()


@router.get(
    "/ready",
    response_model=AssistantHealthResponse,
    summary="Strict readiness probe (200 when ready, 503 otherwise)",
)
async def assistant_ready(
    response: Response,
    rag_service: RAGService = Depends(get_rag_service),
) -> AssistantHealthResponse:
    health = await rag_service.get_health_status()
    if not health.ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return health