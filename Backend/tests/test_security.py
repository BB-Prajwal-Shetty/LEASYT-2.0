from collections.abc import Generator
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
import pytest
from jwt import ExpiredSignatureError, InvalidSignatureError, InvalidTokenError
from pydantic import ValidationError

from app.core import security
from app.core.config import Settings, get_settings
from app.core.security import (
    SecurityConfigurationError,
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)

TEST_SECRET_KEY = "unit-test-only-secret-key-do-not-use-in-production-123456"
OTHER_SECRET_KEY = "different-unit-test-secret-key-do-not-use-in-production-654321"


def _make_settings(
    *,
    secret_key: str | None = TEST_SECRET_KEY,
    algorithm: str = "HS256",
    expire_minutes: int = 30,
) -> Settings:
    """Create isolated Settings without reading a local .env file."""
    return Settings(
        _env_file=None,
        JWT_SECRET_KEY=secret_key,
        JWT_ALGORITHM=algorithm,
        ACCESS_TOKEN_EXPIRE_MINUTES=expire_minutes,
    )


@pytest.fixture(autouse=True)
def _clear_settings_cache() -> Generator[None, None, None]:
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_hash_and_verify_password_success() -> None:
    password = "CorrectHorseBatteryStaple!2026"
    hashed = hash_password(password)

    assert hashed != password
    assert hashed.startswith("$argon2id$")
    assert verify_password(password, hashed) is True


def test_verify_password_rejects_incorrect_or_invalid_hash() -> None:
    hashed = hash_password("MySecurePassword#1")

    assert verify_password("WrongPassword#1", hashed) is False
    assert verify_password("", hashed) is False
    assert verify_password("MySecurePassword#1", "") is False
    assert verify_password("MySecurePassword#1", "not-a-valid-hash") is False


def test_hash_password_generates_unique_hashes_for_identical_passwords() -> None:
    password = "IdenticalPassword123!"
    first_hash = hash_password(password)
    second_hash = hash_password(password)

    assert first_hash != second_hash
    assert verify_password(password, first_hash) is True
    assert verify_password(password, second_hash) is True


def test_create_and_decode_valid_access_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(security, "get_settings", lambda: _make_settings())

    before = datetime.now(UTC)
    token = create_access_token(
        subject="user-uuid-123",
        additional_claims={"role": "customer"},
    )
    after = datetime.now(UTC)

    payload = decode_access_token(token)

    assert payload["sub"] == "user-uuid-123"
    assert payload["type"] == "access"
    assert payload["role"] == "customer"
    assert int(before.timestamp()) <= payload["iat"] <= int(after.timestamp())
    assert payload["exp"] > payload["iat"]


def test_create_access_token_rejects_reserved_claim_override(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(security, "get_settings", lambda: _make_settings())

    with pytest.raises(ValueError, match="reserved JWT claims"):
        create_access_token(
            subject="user-uuid-123",
            additional_claims={"type": "refresh"},
        )


@pytest.mark.parametrize(
    "invalid_delta",
    [timedelta(0), timedelta(minutes=-5)],
)
def test_create_access_token_rejects_non_positive_expires_delta(
    monkeypatch: pytest.MonkeyPatch,
    invalid_delta: timedelta,
) -> None:
    monkeypatch.setattr(security, "get_settings", lambda: _make_settings())

    with pytest.raises(ValueError, match="lifetime must be greater than zero"):
        create_access_token(
            subject="user-uuid-123",
            expires_delta=invalid_delta,
        )


def test_decode_access_token_rejects_expired_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(security, "get_settings", lambda: _make_settings())

    now = datetime.now(UTC)
    expired_token = jwt.encode(
        {
            "sub": "user-uuid-123",
            "iat": now - timedelta(minutes=10),
            "exp": now - timedelta(minutes=5),
            "type": "access",
        },
        TEST_SECRET_KEY,
        algorithm="HS256",
    )

    with pytest.raises(ExpiredSignatureError):
        decode_access_token(expired_token)


def test_decode_access_token_rejects_invalid_signature(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        security,
        "get_settings",
        lambda: _make_settings(secret_key=OTHER_SECRET_KEY),
    )
    token_signed_with_other_key = create_access_token(subject="admin-uuid-456")

    monkeypatch.setattr(
        security,
        "get_settings",
        lambda: _make_settings(secret_key=TEST_SECRET_KEY),
    )

    with pytest.raises(InvalidSignatureError):
        decode_access_token(token_signed_with_other_key)


def test_decode_access_token_rejects_wrong_token_type(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(security, "get_settings", lambda: _make_settings())

    refresh_token = create_access_token(
        subject="user-uuid-123",
        token_type="refresh",
    )

    with pytest.raises(InvalidTokenError, match="Unexpected token type"):
        decode_access_token(refresh_token)


@pytest.mark.parametrize("invalid_expected_type", ["", "   ", None, 123])
def test_decode_access_token_rejects_empty_expected_type(
    monkeypatch: pytest.MonkeyPatch,
    invalid_expected_type: Any,
) -> None:
    monkeypatch.setattr(security, "get_settings", lambda: _make_settings())

    token = create_access_token(subject="user-uuid-123")

    with pytest.raises(ValueError, match="Expected token type"):
        decode_access_token(token, expected_type=invalid_expected_type)


def test_decode_access_token_rejects_malformed_and_incomplete_tokens(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(security, "get_settings", lambda: _make_settings())

    with pytest.raises(InvalidTokenError):
        decode_access_token("not.a.jwt")

    token_missing_type = jwt.encode(
        {
            "sub": "user-uuid-123",
            "iat": datetime.now(UTC),
            "exp": datetime.now(UTC) + timedelta(minutes=10),
        },
        TEST_SECRET_KEY,
        algorithm="HS256",
    )
    with pytest.raises(InvalidTokenError):
        decode_access_token(token_missing_type)


@pytest.mark.parametrize("missing_secret", [None, "", "   "])
def test_missing_jwt_secret_raises_configuration_error(
    monkeypatch: pytest.MonkeyPatch,
    missing_secret: str | None,
) -> None:
    monkeypatch.setattr(
        security,
        "get_settings",
        lambda: _make_settings(secret_key=missing_secret),
    )

    with pytest.raises(SecurityConfigurationError):
        create_access_token(subject="user-uuid-123")

    with pytest.raises(SecurityConfigurationError):
        decode_access_token("header.payload.signature")


@pytest.mark.parametrize("unsupported_algorithm", ["HS512", "none", ""])
def test_unsupported_jwt_algorithm_raises_configuration_error(
    monkeypatch: pytest.MonkeyPatch,
    unsupported_algorithm: str,
) -> None:
    monkeypatch.setattr(
        security,
        "get_settings",
        lambda: _make_settings(algorithm=unsupported_algorithm),
    )

    with pytest.raises(SecurityConfigurationError, match="HS256"):
        create_access_token(subject="user-uuid-123")

    with pytest.raises(SecurityConfigurationError, match="HS256"):
        decode_access_token("header.payload.signature")


@pytest.mark.parametrize("invalid_minutes", [0, -10])
def test_access_token_expire_minutes_must_be_positive(invalid_minutes: int) -> None:
    with pytest.raises(ValidationError):
        _make_settings(expire_minutes=invalid_minutes)