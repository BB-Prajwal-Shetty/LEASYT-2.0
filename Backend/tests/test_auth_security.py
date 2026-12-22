import pytest
from fastapi import HTTPException
from starlette.requests import Request

import app.core.rate_limit as rate_limit


def make_request(client_ip: str = "127.0.0.1") -> Request:
    return Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/auth/login",
            "headers": [],
            "client": (client_ip, 12345),
            "server": ("testserver", 80),
            "scheme": "http",
            "query_string": b"",
        }
    )


def test_sliding_window_blocks_after_limit() -> None:
    limiter = rate_limit.SlidingWindowRateLimiter(
        limit=2, window_seconds=60, max_keys=10
    )

    assert limiter.hit("ip") is None
    assert limiter.hit("ip") is None
    assert limiter.hit("ip") is not None


def test_sliding_window_expires_old_entries(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = {"now": 100.0}
    monkeypatch.setattr(rate_limit.time, "monotonic", lambda: clock["now"])

    limiter = rate_limit.SlidingWindowRateLimiter(
        limit=1, window_seconds=10, max_keys=10
    )

    assert limiter.hit("ip") is None
    assert limiter.hit("ip") is not None

    clock["now"] = 111.0
    assert limiter.hit("ip") is None


def test_release_frees_reserved_slot() -> None:
    limiter = rate_limit.SlidingWindowRateLimiter(
        limit=1, window_seconds=60, max_keys=10
    )

    retry, reservation = limiter.try_acquire("ip")
    assert retry is None and reservation is not None
    assert limiter.release("ip", reservation) is True
    assert limiter.hit("ip") is None


def test_failed_reservation_counts_toward_limit() -> None:
    limiter = rate_limit.SlidingWindowRateLimiter(
        limit=1, window_seconds=60, max_keys=10
    )

    retry, reservation = limiter.try_acquire("ip")
    assert retry is None and reservation is not None
    assert limiter.mark_failed("ip", reservation) is True
    assert limiter.try_acquire("ip")[0] is not None


def test_clear_failures_preserves_other_in_flight_reservations() -> None:
    limiter = rate_limit.SlidingWindowRateLimiter(
        limit=3, window_seconds=60, max_keys=10
    )
    key = "shared-ip-email"

    retry_1, settled_failure_id = limiter.try_acquire(key)
    assert retry_1 is None and settled_failure_id is not None
    assert limiter.mark_failed(key, settled_failure_id) is True

    retry_2, current_login_id = limiter.try_acquire(key)
    assert retry_2 is None and current_login_id is not None

    retry_3, concurrent_inflight_id = limiter.try_acquire(key)
    assert retry_3 is None and concurrent_inflight_id is not None

    blocked_retry, blocked_id = limiter.try_acquire(key)
    assert blocked_retry is not None and blocked_id is None

    limiter.clear_failures(key, exclude_reservation_id=current_login_id)

    assert limiter.mark_failed(key, settled_failure_id) is False
    assert limiter.mark_failed(key, current_login_id) is False

    retry_4, res_4 = limiter.try_acquire(key)
    retry_5, res_5 = limiter.try_acquire(key)
    assert retry_4 is None and res_4 is not None
    assert retry_5 is None and res_5 is not None

    still_blocked_retry, still_blocked_id = limiter.try_acquire(key)
    assert still_blocked_retry is not None and still_blocked_id is None

    assert limiter.mark_failed(key, concurrent_inflight_id) is True



def test_monotonic_clock_is_read_inside_lock_to_preserve_order(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    limiter = rate_limit.SlidingWindowRateLimiter(
        limit=5, window_seconds=60, max_keys=10
    )
    clock = {"now": 100.0}
    lock_states: list[bool] = []

    def checked_monotonic() -> float:
        lock_states.append(limiter._lock.locked())
        clock["now"] += 1.0
        return clock["now"]

    monkeypatch.setattr(rate_limit.time, "monotonic", checked_monotonic)

    retry_1, first_id = limiter.try_acquire("order-key")
    retry_2, second_id = limiter.try_acquire("order-key")
    assert retry_1 is None and first_id is not None
    assert retry_2 is None and second_id is not None

    assert limiter.record("order-key") is True
    limiter.clear_failures("order-key", exclude_reservation_id=first_id)

    assert lock_states == [True, True, True, True]

    timestamps = [entry[0] for entry in limiter._buckets["order-key"]]
    assert timestamps == sorted(timestamps)
    assert len(timestamps) == 1
    assert limiter._buckets["order-key"][0][1] == second_id


def test_limiter_rejects_new_keys_when_capacity_is_full() -> None:
    limiter = rate_limit.SlidingWindowRateLimiter(
        limit=2, window_seconds=60, max_keys=1
    )

    assert limiter.hit("first") is None
    assert limiter.hit("second") is not None


def test_customer_and_admin_email_limits_are_separate() -> None:
    rate_limit.reset_rate_limits()
    request = make_request()
    email = "same@example.com"

    for _ in range(3):
        lease = rate_limit.acquire_login_rate_limit(request, email, is_admin=True)
        rate_limit.mark_login_failed(lease)

    with pytest.raises(HTTPException) as admin_error:
        rate_limit.acquire_login_rate_limit(request, email, is_admin=True)
    assert admin_error.value.status_code == 429

    customer_lease = rate_limit.acquire_login_rate_limit(
        request, email, is_admin=False
    )
    rate_limit.release_login_lease(customer_lease)


def test_customer_failed_login_limit_is_enforced() -> None:
    rate_limit.reset_rate_limits()
    request = make_request()
    email = "customer@example.com"

    for _ in range(5):
        lease = rate_limit.acquire_login_rate_limit(request, email)
        rate_limit.mark_login_failed(lease)

    with pytest.raises(HTTPException) as error:
        rate_limit.acquire_login_rate_limit(request, email)

    assert error.value.status_code == 429
    assert "Retry-After" in error.value.headers


def test_successful_login_clears_failures_for_same_email() -> None:
    rate_limit.reset_rate_limits()
    request = make_request()
    email = "success@example.com"

    failed_lease = rate_limit.acquire_login_rate_limit(request, email)
    rate_limit.mark_login_failed(failed_lease)

    success_lease = rate_limit.acquire_login_rate_limit(request, email)
    rate_limit.clear_failed_login(success_lease)

    next_lease = rate_limit.acquire_login_rate_limit(request, email)
    rate_limit.release_login_lease(next_lease)


def test_register_rate_limit_is_enforced() -> None:
    rate_limit.reset_rate_limits()
    request = make_request()

    for _ in range(10):
        rate_limit.enforce_register_rate_limit(request)

    with pytest.raises(HTTPException) as error:
        rate_limit.enforce_register_rate_limit(request)

    assert error.value.status_code == 429
