from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Literal

import httpx

from app.core.ai_config import AISettings
from app.services.ai.exceptions import (
    OllamaConnectionError,
    OllamaModelUnavailableError,
    OllamaResponseError,
    OllamaTimeoutError,
)

_THINK_BLOCK_RE = re.compile(r"<think>.*?</think>", flags=re.DOTALL | re.IGNORECASE)
_THINKING_MODEL_PREFIXES = ("qwen3", "deepseek-r1", "qwq")


def supports_thinking(model_name: str) -> bool:
    """Return True if the Ollama model family natively accepts the `think` flag."""
    normalized = model_name.strip().lower()
    return any(normalized.startswith(prefix) for prefix in _THINKING_MODEL_PREFIXES)


def strip_thinking_blocks(text: str) -> str:
    """Remove paired thinking blocks and leaked reasoning before a closing marker."""
    cleaned = _THINK_BLOCK_RE.sub("", text).strip()

    closing_tag = re.search(r"</think\s*>", cleaned, flags=re.IGNORECASE)
    if closing_tag:
        cleaned = cleaned[closing_tag.end():].strip()

    return cleaned


@dataclass(frozen=True, slots=True)
class OllamaHealthStatus:
    reachable: bool
    installed_models: tuple[str, ...]
    chat_model_available: bool
    complex_model_available: bool
    embedding_model_available: bool
    error: str | None = None


@dataclass(frozen=True, slots=True)
class OllamaChatResult:
    model: str
    content: str
    done_reason: str | None = None


def _model_matches(installed: set[str], target: str) -> bool:
    """Match exact tag or `:latest` alias when checking Ollama `/api/tags`."""
    if target in installed:
        return True
    if ":" not in target and f"{target}:latest" in installed:
        return True
    return False


def _is_model_not_found_error(status_code: int, error_text: str) -> bool:
    lower = error_text.lower()
    if "model" in lower and ("not found" in lower or "pull" in lower or "does not exist" in lower):
        return True
    # Only treat bare 404 as missing model if an error payload mentions model/not found
    return status_code == 404 and "not found" in lower and "page not found" not in lower


def _is_unsupported_endpoint_error(status_code: int, error_text: str) -> bool:
    lower = error_text.lower()
    if status_code == 405:
        return True
    if status_code == 404 and not _is_model_not_found_error(status_code, error_text):
        return True
    return "404 page not found" in lower


def _is_unsupported_think_error(status_code: int, error_text: str) -> bool:
    lower = error_text.lower()
    return status_code == 400 and "think" in lower


class OllamaClient:
    """
    Asynchronous HTTP client for local Ollama (0.40.25+) inference and embeddings.

    Supports `/api/embed` (primary batch endpoint) with automatic compatibility fallback
    to legacy `/api/embeddings` if an Ollama endpoint returns unsupported 404/405.
    """

    def __init__(
        self,
        settings: AISettings,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._settings = settings
        self._external_client = http_client

    def _build_client(self, timeout_seconds: float) -> httpx.AsyncClient:
        timeout = httpx.Timeout(
            connect=min(5.0, timeout_seconds),
            read=timeout_seconds,
            write=min(10.0, timeout_seconds),
            pool=5.0,
        )
        return httpx.AsyncClient(
            base_url=self._settings.OLLAMA_BASE_URL,
            timeout=timeout,
        )

    async def _send_raw(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
        timeout_seconds: float | None = None,
    ) -> httpx.Response:
        effective_timeout = timeout_seconds or self._settings.AI_REQUEST_TIMEOUT_SECONDS
        try:
            if self._external_client is not None:
                return await self._external_client.request(
                    method,
                    path,
                    json=json_body,
                    timeout=effective_timeout,
                )
            async with self._build_client(effective_timeout) as client:
                return await client.request(method, path, json=json_body)
        except httpx.TimeoutException as exc:
            raise OllamaTimeoutError(
                detail=f"Ollama request to {path} timed out after {effective_timeout}s: {exc}"
            ) from exc
        except httpx.RequestError as exc:
            raise OllamaConnectionError(
                detail=f"Failed to connect to Ollama at {self._settings.OLLAMA_BASE_URL}: {exc}"
            ) from exc

    @staticmethod
    def _extract_payload_and_error(response: httpx.Response) -> tuple[dict[str, Any] | None, str]:
        try:
            parsed = response.json()
            if isinstance(parsed, dict):
                err = parsed.get("error")
                return parsed, err if isinstance(err, str) else ""
        except ValueError:
            pass
        return None, response.text.strip()

    def _parse_response(self, response: httpx.Response, path: str) -> dict[str, Any]:
        payload, error_text = self._extract_payload_and_error(response)

        if _is_model_not_found_error(response.status_code, error_text):
            raise OllamaModelUnavailableError(
                "Requested local AI model is not installed in Ollama.",
                detail=f"Ollama missing model on {path}: {error_text or response.text}",
            )

        if _is_unsupported_endpoint_error(response.status_code, error_text):
            raise OllamaResponseError(
                "Local Ollama server does not support the requested API endpoint.",
                detail=f"Ollama unsupported endpoint {path} (HTTP {response.status_code}): {error_text}",
            )

        if response.status_code >= 400:
            raise OllamaResponseError(
                detail=(
                    f"Ollama returned HTTP {response.status_code} on {path}: "
                    f"{error_text or response.text[:300]}"
                )
            )

        if payload is None:
            raise OllamaResponseError(
                detail=f"Ollama returned non-JSON or non-object payload on {path}"
            )
        if error_text:
            raise OllamaResponseError(detail=f"Ollama error on {path}: {error_text}")
        return payload

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
        timeout_seconds: float | None = None,
    ) -> dict[str, Any]:
        response = await self._send_raw(
            method,
            path,
            json_body=json_body,
            timeout_seconds=timeout_seconds,
        )
        return self._parse_response(response, path)

    async def list_models(self) -> list[str]:
        payload = await self._request(
            "GET",
            "/api/tags",
            timeout_seconds=self._settings.AI_HEALTH_TIMEOUT_SECONDS,
        )
        models = payload.get("models")
        if not isinstance(models, list):
            raise OllamaResponseError(detail="Ollama /api/tags missing 'models' list")

        names: list[str] = []
        for entry in models:
            if isinstance(entry, dict) and isinstance(entry.get("name"), str):
                names.append(entry["name"])
        return names

    async def check_health(self) -> OllamaHealthStatus:
        try:
            installed_list = await self.list_models()
        except (OllamaConnectionError, OllamaTimeoutError, OllamaResponseError) as exc:
            return OllamaHealthStatus(
                reachable=False,
                installed_models=(),
                chat_model_available=False,
                complex_model_available=False,
                embedding_model_available=False,
                error=exc.user_message,
            )

        installed_set = set(installed_list)
        return OllamaHealthStatus(
            reachable=True,
            installed_models=tuple(installed_list),
            chat_model_available=_model_matches(installed_set, self._settings.AI_CHAT_MODEL),
            complex_model_available=_model_matches(
                installed_set, self._settings.AI_COMPLEX_CHAT_MODEL
            ),
            embedding_model_available=_model_matches(
                installed_set, self._settings.AI_EMBEDDING_MODEL
            ),
            error=None,
        )

    def select_model(
        self,
        tier: Literal["standard", "complex", "fallback"] = "standard",
    ) -> str:
        return self._settings.select_chat_model(tier)

    async def chat(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
        max_tokens: int | None = None,
        temperature: float | None = None,
        disable_thinking: bool | None = None,
    ) -> OllamaChatResult:
        selected_model = (model or self._settings.AI_CHAT_MODEL).strip()
        should_disable_thinking = (
            (not self._settings.AI_THINKING_ENABLED)
            if disable_thinking is None
            else disable_thinking
        )

        body: dict[str, Any] = {
            "model": selected_model,
            "messages": messages,
            "stream": False,
            "keep_alive": self._settings.AI_OLLAMA_KEEP_ALIVE,
            "options": {
                "num_ctx": self._settings.AI_OLLAMA_NUM_CTX,
                "num_predict": max_tokens or self._settings.AI_MAX_RESPONSE_TOKENS,
                "temperature": (
                    self._settings.AI_OLLAMA_TEMPERATURE
                    if temperature is None
                    else temperature
                ),
            },
        }
        send_think = should_disable_thinking and supports_thinking(selected_model)
        if send_think:
            body["think"] = False

        response = await self._send_raw("POST", "/api/chat", json_body=body)
        _, error_text = self._extract_payload_and_error(response)

        # Safe fallback if this Ollama build or model tag rejects the `think` field
        if send_think and _is_unsupported_think_error(response.status_code, error_text):
            fallback_body = dict(body)
            fallback_body.pop("think", None)
            response = await self._send_raw("POST", "/api/chat", json_body=fallback_body)

        payload = self._parse_response(response, "/api/chat")
        message_obj = payload.get("message")
        if not isinstance(message_obj, dict):
            raise OllamaResponseError(detail="Ollama /api/chat missing 'message' object")

        raw_content = message_obj.get("content")
        if not isinstance(raw_content, str):
            raise OllamaResponseError(detail="Ollama /api/chat message missing 'content'")

        cleaned_content = strip_thinking_blocks(raw_content)
        if not cleaned_content:
            raise OllamaResponseError(detail="Ollama returned an empty assistant message")

        done_reason = payload.get("done_reason")
        return OllamaChatResult(
            model=str(payload.get("model") or selected_model),
            content=cleaned_content,
            done_reason=done_reason if isinstance(done_reason, str) else None,
        )

    async def embed(
        self,
        inputs: list[str],
        *,
        model: str | None = None,
    ) -> list[list[float]]:
        if not inputs:
            return []

        selected_model = (model or self._settings.AI_EMBEDDING_MODEL).strip()
        body: dict[str, Any] = {
            "model": selected_model,
            "input": inputs,
            "keep_alive": self._settings.AI_OLLAMA_KEEP_ALIVE,
        }

        response = await self._send_raw("POST", "/api/embed", json_body=body)
        _, error_text = self._extract_payload_and_error(response)

        if _is_unsupported_endpoint_error(response.status_code, error_text):
            return await self._embed_legacy(inputs, model=selected_model)

        payload = self._parse_response(response, "/api/embed")
        embeddings = payload.get("embeddings")
        if not isinstance(embeddings, list):
            raise OllamaResponseError(detail="Ollama /api/embed missing 'embeddings' list")
        return embeddings

    async def _embed_legacy(
        self,
        inputs: list[str],
        *,
        model: str,
    ) -> list[list[float]]:
        """Compatibility fallback for Ollama servers that only expose `/api/embeddings`."""
        vectors: list[list[float]] = []
        for text in inputs:
            payload = await self._request(
                "POST",
                "/api/embeddings",
                json_body={
                    "model": model,
                    "prompt": text,
                    "keep_alive": self._settings.AI_OLLAMA_KEEP_ALIVE,
                },
            )
            vec = payload.get("embedding")
            if not isinstance(vec, list):
                raise OllamaResponseError(
                    detail="Ollama /api/embeddings missing 'embedding' list"
                )
            vectors.append(vec)
        return vectors