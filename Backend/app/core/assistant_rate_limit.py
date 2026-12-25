from __future__ import annotations

import asyncio
import ipaddress
import time
from collections import OrderedDict, deque
from typing import Callable

from fastapi import Depends, HTTPException, Request, status

from app.core.ai_config import AISettings, get_ai_settings
from app.services.ai.exceptions import RateLimitExceededError


class InMemoryRateLimiter:
    """
    Async-safe sliding-window rate limiter without external Redis dependencies.

    Prototype operational limits (Batch 1):
    - Stored state resets whenever the backend process restarts.
    - Rate-limit counters are per-process and are not shared across multiple workers.
    """

    def __init__(
        self,
        max_requests: int,
        window_seconds: int,
        *,
        max_clients: int = 10000,
        clock: Callable[[], float] | None = None,
    ) -> None:
        if max_requests < 1:
            raise ValueError("max_requests must be >= 1")
        if window_seconds < 1:
            raise ValueError("window_seconds must be >= 1")
        if max_clients < 1:
            raise ValueError("max_clients must be >= 1")

        self._max_requests = max_requests
        self._window_seconds = window_seconds
        self._max_clients = max_clients
        self._clock = clock or time.monotonic
        self._events: OrderedDict[str, deque[float]] = OrderedDict()
        self._lock = asyncio.Lock()

    def _prune_expired_locked(self, cutoff: float) -> None:
        expired_keys: list[str] = []
        for client_key, bucket in self._events.items():
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if not bucket:
                expired_keys.append(client_key)

        for client_key in expired_keys:
            del self._events[client_key]

    async def check(self, key: str) -> None:
        """Record a request for `key` or raise RateLimitExceededError."""
        now = self._clock()
        cutoff = now - self._window_seconds

        async with self._lock:
            bucket = self._events.get(key)
            if bucket is not None:
                while bucket and bucket[0] <= cutoff:
                    bucket.popleft()
                if not bucket:
                    del self._events[key]
                    bucket = None

            if bucket is not None and len(bucket) >= self._max_requests:
                self._events.move_to_end(key)
                retry_after = max(1, int(bucket[0] + self._window_seconds - now) + 1)
                raise RateLimitExceededError(
                    f"Too many assistant requests. Please retry in {retry_after} seconds.",
                    retry_after_seconds=retry_after,
                )

            if bucket is None:
                if len(self._events) >= self._max_clients:
                    self._prune_expired_locked(cutoff)
                while len(self._events) >= self._max_clients:
                    self._events.popitem(last=False)
                bucket = deque()
                self._events[key] = bucket

            bucket.append(now)
            self._events.move_to_end(key)

    @property
    def tracked_client_count(self) -> int:
        return len(self._events)


_rate_limiter_cache: dict[tuple[int, int, int], InMemoryRateLimiter] = {}


def get_rate_limiter(
    settings: AISettings = Depends(get_ai_settings),
) -> InMemoryRateLimiter:
    key = (
        settings.AI_RATE_LIMIT_REQUESTS,
        settings.AI_RATE_LIMIT_WINDOW_SECONDS,
        settings.AI_RATE_LIMIT_MAX_CLIENTS,
    )
    limiter = _rate_limiter_cache.get(key)
    if limiter is None:
        limiter = InMemoryRateLimiter(
            max_requests=settings.AI_RATE_LIMIT_REQUESTS,
            window_seconds=settings.AI_RATE_LIMIT_WINDOW_SECONDS,
            max_clients=settings.AI_RATE_LIMIT_MAX_CLIENTS,
        )
        _rate_limiter_cache[key] = limiter
    return limiter


def _normalize_ip(raw_ip: str | None) -> str | None:
    if not raw_ip:
        return None
    try:
        return str(ipaddress.ip_address(raw_ip.strip()))
    except ValueError:
        return None


def extract_client_key(request: Request, settings: AISettings) -> str:
    """
    Determine client rate-limit key without blindly trusting spoofable headers.

    `X-Forwarded-For` is ignored unless `AI_TRUST_PROXY_HEADERS` is True AND the
    immediate peer IP (`request.client.host`) belongs to `AI_TRUSTED_PROXY_IPS`.
    """
    peer_ip = _normalize_ip(request.client.host if request.client else None)

    if (
        settings.AI_TRUST_PROXY_HEADERS
        and peer_ip is not None
        and peer_ip in set(settings.AI_TRUSTED_PROXY_IPS)
    ):
        forwarded_for = request.headers.get("x-forwarded-for", "")
        if forwarded_for:
            trusted_set = set(settings.AI_TRUSTED_PROXY_IPS)
            hops = [part.strip() for part in forwarded_for.split(",") if part.strip()]
            # Walk right-to-left past trusted proxies to prevent left-side spoofing
            for hop in reversed(hops):
                normalized_hop = _normalize_ip(hop)
                if normalized_hop is not None and normalized_hop not in trusted_set:
                    return f"assistant:{normalized_hop}"

    return f"assistant:{peer_ip or 'unknown'}"


async def rate_limit_assistant_requests(
    request: Request,
    settings: AISettings = Depends(get_ai_settings),
    limiter: InMemoryRateLimiter = Depends(get_rate_limiter),
) -> None:
    """FastAPI dependency enforcing per-client sliding-window limits."""
    try:
        await limiter.check(extract_client_key(request, settings))
    except RateLimitExceededError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=exc.user_message,
            headers={"Retry-After": str(exc.retry_after_seconds)},
        ) from exc
