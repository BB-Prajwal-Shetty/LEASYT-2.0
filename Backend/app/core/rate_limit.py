import hashlib
import math
import threading
import time
from collections import deque
from dataclasses import dataclass

from fastapi import HTTPException, Request, status

_MAX_TRACKED_KEYS = 10_000


@dataclass(frozen=True)
class LoginRateLimitLease:
    """Handle for an atomically reserved per-(IP, email) login slot."""

    key: str
    reservation_id: int
    is_admin: bool


class SlidingWindowRateLimiter:
    """Thread-safe, memory-bounded, single-process sliding-window rate limiter.

    Each bucket entry is stored as (timestamp, reservation_id, is_failed).
    Active buckets are never evicted when capacity is reached. Expired entries are
    pruned first; if all max_keys buckets remain active, new untracked keys fail
    closed until capacity opens.
    """

    def __init__(
        self,
        *,
        limit: int,
        window_seconds: float,
        max_keys: int = _MAX_TRACKED_KEYS,
    ) -> None:
        if limit <= 0:
            raise ValueError("Rate limit must be greater than zero.")
        if window_seconds <= 0:
            raise ValueError("Rate limit window must be greater than zero.")
        if max_keys <= 0:
            raise ValueError("max_keys must be greater than zero.")

        self.limit = limit
        self.window_seconds = window_seconds
        self.max_keys = max_keys
        self._buckets: dict[str, deque[tuple[float, int, bool]]] = {}
        self._next_id = 0
        self._lock = threading.Lock()

    def _allocate_id(self) -> int:
        self._next_id += 1
        return self._next_id

    def _prune_bucket(
        self,
        key: str,
        now: float,
    ) -> deque[tuple[float, int, bool]] | None:
        bucket = self._buckets.get(key)
        if bucket is None:
            return None
        cutoff = now - self.window_seconds
        while bucket and bucket[0][0] <= cutoff:
            bucket.popleft()
        if not bucket:
            del self._buckets[key]
            return None
        return bucket

    def _prune_expired(self, now: float) -> None:
        cutoff = now - self.window_seconds
        expired_keys = [
            key
            for key, bucket in list(self._buckets.items())
            if not bucket or bucket[-1][0] <= cutoff
        ]
        for key in expired_keys:
            del self._buckets[key]

    def _retry_after_seconds(
        self,
        bucket: deque[tuple[float, int, bool]],
        now: float,
    ) -> int:
        remaining = self.window_seconds - (now - bucket[0][0])
        return max(1, math.ceil(remaining))

    def _capacity_retry_after_seconds(self, now: float) -> int:
        if not self._buckets:
            return 1
        soonest_expiry = min(
            bucket[-1][0] + self.window_seconds
            for bucket in self._buckets.values()
            if bucket
        )
        return max(1, math.ceil(soonest_expiry - now))

    def _has_capacity_for_new_key(self, now: float) -> bool:
        if len(self._buckets) < self.max_keys:
            return True
        self._prune_expired(now)
        return len(self._buckets) < self.max_keys

    def try_acquire(self, key: str) -> tuple[int | None, int | None]:
        """Atomically reserve an in-flight slot using lock-ordered monotonic time.

        Returns (None, reservation_id) when allowed, or (retry_after, None) when
        the key is limited or the limiter is saturated.
        """
        with self._lock:
            now = time.monotonic()
            bucket = self._prune_bucket(key, now)
            if bucket is not None:
                if len(bucket) >= self.limit:
                    return self._retry_after_seconds(bucket, now), None
                reservation_id = self._allocate_id()
                bucket.append((now, reservation_id, False))
                return None, reservation_id

            if not self._has_capacity_for_new_key(now):
                return self._capacity_retry_after_seconds(now), None

            reservation_id = self._allocate_id()
            self._buckets[key] = deque(((now, reservation_id, False),))
            return None, reservation_id

    def mark_failed(self, key: str, reservation_id: int) -> bool:
        """Mark an existing in-flight reservation as a settled failure in place."""
        with self._lock:
            bucket = self._buckets.get(key)
            if bucket is None:
                return False
            for idx, (timestamp, entry_id, _is_failed) in enumerate(bucket):
                if entry_id == reservation_id:
                    bucket[idx] = (timestamp, entry_id, True)
                    return True
            return False

    def release(self, key: str, reservation_id: int) -> bool:
        """Remove a specific previously acquired reservation, if still present."""
        with self._lock:
            bucket = self._buckets.get(key)
            if bucket is None:
                return False
            for idx, entry in enumerate(bucket):
                if entry[1] == reservation_id:
                    del bucket[idx]
                    if not bucket:
                        del self._buckets[key]
                    return True
            return False

    def clear_failures(
        self,
        key: str,
        *,
        exclude_reservation_id: int | None = None,
    ) -> None:
        """Clear settled failures (and exclude_reservation_id) while preserving in-flight slots."""
        with self._lock:
            now = time.monotonic()
            bucket = self._prune_bucket(key, now)
            if bucket is None:
                return
            remaining = deque(
                entry
                for entry in bucket
                if not entry[2] and entry[1] != exclude_reservation_id
            )
            if remaining:
                self._buckets[key] = remaining
            else:
                del self._buckets[key]

    def hit(self, key: str) -> int | None:
        """Atomically record an event and return Retry-After seconds if limited/saturated."""
        retry_after, _ = self.try_acquire(key)
        return retry_after

    def record(self, key: str) -> bool:
        """Record a settled failure without evicting active buckets; return False if saturated."""
        with self._lock:
            now = time.monotonic()
            bucket = self._prune_bucket(key, now)
            if bucket is not None:
                bucket.append((now, self._allocate_id(), True))
                return True

            if not self._has_capacity_for_new_key(now):
                return False

            self._buckets[key] = deque(((now, self._allocate_id(), True),))
            return True

    def clear(self, key: str) -> None:
        """Remove all tracked state for a specific key."""
        with self._lock:
            self._buckets.pop(key, None)

    def reset(self) -> None:
        """Clear all tracked state."""
        with self._lock:
            self._buckets.clear()
            self._next_id = 0


def _hash_ip_and_email(client_ip: str, email: str) -> str:
    """Hash (client_ip, normalized_email) with SHA-256 to avoid retaining raw emails."""
    normalized = f"{client_ip.strip()}\x00{email.strip().lower()}".encode("utf-8")
    return hashlib.sha256(normalized).hexdigest()


def get_client_ip(request: Request) -> str:
    """Return the direct peer IP address without trusting spoofable forwarding headers.

    Deployment note (Render / reverse proxy): behind a proxy, request.client.host is
    the proxy IP unless Uvicorn is explicitly configured with --proxy-headers and a
    restricted --forwarded-allow-ips matching your trusted proxy IP/CIDR.
    """
    if request.client is None or not request.client.host:
        return "unknown"
    return request.client.host.strip() or "unknown"


def _too_many_requests_exception(retry_after: int) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail="Too many authentication attempts. Please try again later.",
        headers={"Retry-After": str(retry_after)},
    )


# Single-process limiters (use a shared store such as Redis for multi-worker deployments).
customer_register_ip_limiter = SlidingWindowRateLimiter(limit=10, window_seconds=60)
customer_login_ip_limiter = SlidingWindowRateLimiter(limit=10, window_seconds=60)
customer_login_ip_email_limiter = SlidingWindowRateLimiter(limit=5, window_seconds=60)
admin_login_ip_limiter = SlidingWindowRateLimiter(limit=5, window_seconds=60)
admin_login_ip_email_limiter = SlidingWindowRateLimiter(limit=3, window_seconds=60)

_ALL_LIMITERS = (
    customer_register_ip_limiter,
    customer_login_ip_limiter,
    customer_login_ip_email_limiter,
    admin_login_ip_limiter,
    admin_login_ip_email_limiter,
)


def _get_ip_email_limiter(is_admin: bool) -> SlidingWindowRateLimiter:
    return admin_login_ip_email_limiter if is_admin else customer_login_ip_email_limiter


def enforce_register_rate_limit(request: Request) -> None:
    """Limit customer registration attempts per direct client IP."""
    retry_after = customer_register_ip_limiter.hit(get_client_ip(request))
    if retry_after is not None:
        raise _too_many_requests_exception(retry_after)


def acquire_login_rate_limit(
    request: Request,
    email: str,
    *,
    is_admin: bool = False,
) -> LoginRateLimitLease:
    """Atomically enforce per-IP limits and reserve a per-(IP, email) login slot."""
    client_ip = get_client_ip(request)
    ip_limiter = admin_login_ip_limiter if is_admin else customer_login_ip_limiter
    ip_email_limiter = _get_ip_email_limiter(is_admin)

    retry_after = ip_limiter.hit(client_ip)
    if retry_after is not None:
        raise _too_many_requests_exception(retry_after)

    scoped_key = _hash_ip_and_email(client_ip, email)
    scoped_retry_after, reservation_id = ip_email_limiter.try_acquire(scoped_key)
    if scoped_retry_after is not None or reservation_id is None:
        raise _too_many_requests_exception(scoped_retry_after or 1)

    return LoginRateLimitLease(
        key=scoped_key,
        reservation_id=reservation_id,
        is_admin=is_admin,
    )


def mark_login_failed(lease: LoginRateLimitLease) -> None:
    """Mark the reserved per-(IP, email) login slot as a settled failure."""
    _get_ip_email_limiter(lease.is_admin).mark_failed(lease.key, lease.reservation_id)


def release_login_lease(lease: LoginRateLimitLease) -> None:
    """Release an unused per-(IP, email) login reservation (e.g., on 403 or 500)."""
    _get_ip_email_limiter(lease.is_admin).release(lease.key, lease.reservation_id)


def clear_failed_login(lease: LoginRateLimitLease) -> None:
    """Clear settled failures and this lease while keeping other in-flight reservations."""
    _get_ip_email_limiter(lease.is_admin).clear_failures(
        lease.key,
        exclude_reservation_id=lease.reservation_id,
    )


def reset_rate_limits() -> None:
    """Reset all in-memory authentication rate limiters (intended for isolated tests)."""
    for limiter in _ALL_LIMITERS:
        limiter.reset()