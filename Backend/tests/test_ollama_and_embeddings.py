from __future__ import annotations

import json
import math

import httpx
import pytest

from app.core.ai_config import AISettings
from app.services.ai.embeddings import EmbeddingService
from app.services.ai.exceptions import (
    EmbeddingValidationError,
    OllamaConnectionError,
    OllamaModelUnavailableError,
    OllamaResponseError,
    OllamaTimeoutError,
)
from app.services.ai.ollama_client import OllamaClient


def _make_settings(**overrides: object) -> AISettings:
    return AISettings(_env_file=None, **overrides)


@pytest.mark.asyncio
async def test_ollama_health_success() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/tags"
        return httpx.Response(
            200,
            json={
                "models": [
                    {"name": "qwen3:4b"},
                    {"name": "qwen3:8b"},
                    {"name": "nomic-embed-text:latest"},
                ]
            },
        )

    async with httpx.AsyncClient(
        base_url="http://localhost:11434",
        transport=httpx.MockTransport(handler),
    ) as http_client:
        health = await OllamaClient(_make_settings(), http_client=http_client).check_health()

    assert health.reachable is True
    assert health.chat_model_available is True
    assert health.complex_model_available is True
    assert health.embedding_model_available is True
    assert health.error is None


@pytest.mark.asyncio
async def test_ollama_chat_disables_thinking_and_strips_tags() -> None:
    captured_payload: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal captured_payload
        captured_payload = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={
                "model": "qwen3:4b",
                "message": {
                    "role": "assistant",
                    "content": "<think>internal reasoning</think>Refunds take 5 business days.",
                },
                "done_reason": "stop",
            },
        )

    async with httpx.AsyncClient(
        base_url="http://localhost:11434",
        transport=httpx.MockTransport(handler),
    ) as http_client:
        result = await OllamaClient(_make_settings(), http_client=http_client).chat(
            [{"role": "user", "content": "Refund timeline?"}]
        )

    assert captured_payload["think"] is False
    assert result.content == "Refunds take 5 business days."

@pytest.mark.asyncio
async def test_ollama_chat_strips_unmatched_thinking_closing_tag() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "model": "qwen3:4b",
                "message": {
                    "role": "assistant",
                    "content": (
                        "Internal reasoning</think>"
                        "Jinjurli Ollama test successful"
                    ),
                },
                "done_reason": "stop",
            },
        )

    async with httpx.AsyncClient(
        base_url="http://localhost:11434",
        transport=httpx.MockTransport(handler),
    ) as http_client:
        result = await OllamaClient(
            _make_settings(), http_client=http_client
        ).chat(
            [{"role": "user", "content": "Reply with the test message."}]
        )

    assert result.content == "Jinjurli Ollama test successful"
@pytest.mark.asyncio
async def test_ollama_chat_retries_without_think_if_rejected_with_400() -> None:
    calls: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content.decode("utf-8"))
        calls.append(payload)
        if "think" in payload:
            return httpx.Response(400, json={"error": 'unknown field "think"'})
        return httpx.Response(
            200,
            json={"model": "qwen3:4b", "message": {"role": "assistant", "content": "Confirmed."}},
        )

    async with httpx.AsyncClient(
        base_url="http://localhost:11434",
        transport=httpx.MockTransport(handler),
    ) as http_client:
        result = await OllamaClient(_make_settings(), http_client=http_client).chat(
            [{"role": "user", "content": "Hello"}]
        )

    assert len(calls) == 2
    assert "think" in calls[0]
    assert "think" not in calls[1]
    assert result.content == "Confirmed."


@pytest.mark.asyncio
async def test_ollama_chat_omits_think_for_qwen25_fallback() -> None:
    captured_payload: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal captured_payload
        captured_payload = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={
                "model": "qwen2.5:1.5b",
                "message": {"role": "assistant", "content": "Fallback response."},
            },
        )

    async with httpx.AsyncClient(
        base_url="http://localhost:11434",
        transport=httpx.MockTransport(handler),
    ) as http_client:
        client = OllamaClient(_make_settings(), http_client=http_client)
        result = await client.chat(
            [{"role": "user", "content": "Hello"}],
            model=client.select_model("fallback"),
        )

    assert "think" not in captured_payload
    assert result.content == "Fallback response."


@pytest.mark.asyncio
async def test_ollama_missing_model_vs_unsupported_endpoint_and_network_errors() -> None:
    def missing_model_handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"error": "model 'qwen3:99b' not found"})

    def unsupported_embed_endpoint_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/embed":
            return httpx.Response(404, text="404 page not found")
        if request.url.path == "/api/embeddings":
            return httpx.Response(404, text="404 page not found")
        return httpx.Response(500)

    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    def connect_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    async with httpx.AsyncClient(
        base_url="http://localhost:11434",
        transport=httpx.MockTransport(missing_model_handler),
    ) as hc:
        with pytest.raises(OllamaModelUnavailableError):
            await OllamaClient(_make_settings(), http_client=hc).chat(
                [{"role": "user", "content": "hi"}], model="qwen3:99b"
            )

    async with httpx.AsyncClient(
        base_url="http://localhost:11434",
        transport=httpx.MockTransport(unsupported_embed_endpoint_handler),
    ) as hc:
        with pytest.raises(OllamaResponseError):
            await OllamaClient(_make_settings(), http_client=hc).embed(["hello"])

    async with httpx.AsyncClient(
        base_url="http://localhost:11434",
        transport=httpx.MockTransport(timeout_handler),
    ) as hc:
        with pytest.raises(OllamaTimeoutError):
            await OllamaClient(_make_settings(), http_client=hc).chat(
                [{"role": "user", "content": "hi"}]
            )

    async with httpx.AsyncClient(
        base_url="http://localhost:11434",
        transport=httpx.MockTransport(connect_handler),
    ) as hc:
        with pytest.raises(OllamaConnectionError):
            await OllamaClient(_make_settings(), http_client=hc).chat(
                [{"role": "user", "content": "hi"}]
            )


@pytest.mark.asyncio
async def test_embedding_primary_api_embed_and_legacy_embeddings_fallback() -> None:
    captured_inputs: list[str] = []

    def primary_handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/embed"
        payload = json.loads(request.content.decode("utf-8"))
        captured_inputs.extend(payload["input"])
        return httpx.Response(
            200,
            json={
                "model": "nomic-embed-text",
                "embeddings": [[3.0, 4.0] for _ in payload["input"]],
            },
        )

    async with httpx.AsyncClient(
        base_url="http://localhost:11434",
        transport=httpx.MockTransport(primary_handler),
    ) as hc:
        settings = _make_settings()
        svc = EmbeddingService(settings, OllamaClient(settings, http_client=hc))
        doc_vecs = await svc.embed_documents(["Rental deposit policy"])
        query_vec = await svc.embed_query("What is the deposit?")

    assert captured_inputs[0].startswith("search_document: ")
    assert captured_inputs[1].startswith("search_query: ")
    assert math.isclose(doc_vecs[0][0], 0.6, rel_tol=1e-5)
    assert math.isclose(doc_vecs[0][1], 0.8, rel_tol=1e-5)
    assert len(doc_vecs[0]) == len(query_vec) == 2

    def legacy_fallback_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/embed":
            return httpx.Response(404, text="404 page not found")
        assert request.url.path == "/api/embeddings"
        payload = json.loads(request.content.decode("utf-8"))
        assert "prompt" in payload
        return httpx.Response(200, json={"embedding": [6.0, 8.0]})

    async with httpx.AsyncClient(
        base_url="http://localhost:11434",
        transport=httpx.MockTransport(legacy_fallback_handler),
    ) as hc:
        settings = _make_settings()
        svc = EmbeddingService(settings, OllamaClient(settings, http_client=hc))
        legacy_vecs = await svc.embed_documents(["Policy A", "Policy B"])

    assert len(legacy_vecs) == 2
    assert math.isclose(legacy_vecs[0][0], 0.6, rel_tol=1e-5)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "bad_embeddings",
    [
        [],  # wrong count
        [[]],  # empty vector
        [[0.0, 0.0]],  # zero norm
        [[float("nan"), 1.0]],  # non-finite
        [[1e250, 1e250]],  # norm overflow in float32 / infinite norm
        [["bad", "vector"]],  # non-numeric
    ],
)
async def test_embedding_service_rejects_invalid_vectors(bad_embeddings: list[object]) -> None:
    settings = _make_settings()

    class StubOllama(OllamaClient):
        async def embed(self, inputs: list[str], *, model: str | None = None) -> list[list[float]]:
            return bad_embeddings  # type: ignore[return-value]

    svc = EmbeddingService(settings, StubOllama(settings))
    with pytest.raises(EmbeddingValidationError):
        await svc.embed_query("deposit policy")