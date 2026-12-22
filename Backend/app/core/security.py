from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from jwt import InvalidTokenError
from pwdlib import PasswordHash
from pwdlib.exceptions import UnknownHashError
from pwdlib.hashers.argon2 import Argon2Hasher

from app.core.config import get_settings

ACCESS_TOKEN_TYPE = "access"
_RESERVED_CLAIMS = frozenset({"sub", "iat", "exp", "type"})

# Explicitly configure Argon2id for password hashing and verification.
_password_hasher = PasswordHash((Argon2Hasher(),))


class SecurityConfigurationError(RuntimeError):
    """Raised when required JWT configuration is missing or invalid."""


def _get_jwt_settings() -> tuple[str, str, int]:
    """Return validated JWT settings from application configuration."""
    settings = get_settings()
    secret_key = settings.JWT_SECRET_KEY
    if not secret_key or not secret_key.strip():
        raise SecurityConfigurationError(
            "JWT_SECRET_KEY is not configured. Set a strong random secret in the environment."
        )
    if settings.JWT_ALGORITHM != "HS256":
        raise SecurityConfigurationError("JWT_ALGORITHM must be HS256.")
    return secret_key, settings.JWT_ALGORITHM, settings.ACCESS_TOKEN_EXPIRE_MINUTES


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    if not isinstance(password, str) or not password:
        raise ValueError("Password must be a non-empty string.")
    return _password_hasher.hash(password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored Argon2id password hash."""
    if not isinstance(plain_password, str) or not plain_password:
        return False
    if not isinstance(password_hash, str) or not password_hash:
        return False
    try:
        return _password_hasher.verify(plain_password, password_hash)
    except UnknownHashError:
        return False


def create_access_token(
    subject: str,
    expires_delta: timedelta | None = None,
    token_type: str = ACCESS_TOKEN_TYPE,
    additional_claims: dict[str, Any] | None = None,
) -> str:
    """Create a signed JWT containing sub, iat, exp, and type claims."""
    if not isinstance(subject, str) or not subject.strip():
        raise ValueError("Token subject must be a non-empty string.")
    if not isinstance(token_type, str) or not token_type.strip():
        raise ValueError("Token type must be a non-empty string.")

    secret_key, algorithm, default_expire_minutes = _get_jwt_settings()
    now = datetime.now(UTC)
    lifetime = (
        expires_delta
        if expires_delta is not None
        else timedelta(minutes=default_expire_minutes)
    )
    if lifetime <= timedelta(0):
        raise ValueError("Token lifetime must be greater than zero.")
    expire = now + lifetime

    payload: dict[str, Any] = {}
    if additional_claims:
        overlapping = _RESERVED_CLAIMS.intersection(additional_claims)
        if overlapping:
            names = ", ".join(sorted(overlapping))
            raise ValueError(f"Cannot override reserved JWT claims: {names}.")
        payload.update(additional_claims)

    payload.update(
        {
            "sub": subject,
            "iat": now,
            "exp": expire,
            "type": token_type,
        }
    )

    return jwt.encode(payload, secret_key, algorithm=algorithm)


def decode_access_token(
    token: str,
    expected_type: str = ACCESS_TOKEN_TYPE,
) -> dict[str, Any]:
    """Decode and validate a JWT signature, expiration, required claims, and token type."""
    if not isinstance(token, str) or not token.strip():
        raise InvalidTokenError("Token must be a non-empty string.")
    if not isinstance(expected_type, str) or not expected_type.strip():
        raise ValueError("Expected token type must be a non-empty string.")

    secret_key, algorithm, _ = _get_jwt_settings()

    payload = jwt.decode(
        token,
        secret_key,
        algorithms=[algorithm],
        options={"require": ["sub", "iat", "exp", "type"]},
    )

    subject = payload.get("sub")
    if not isinstance(subject, str) or not subject.strip():
        raise InvalidTokenError("Token subject claim is invalid.")

    token_type = payload.get("type")
    if token_type != expected_type:
        raise InvalidTokenError("Unexpected token type.")

    return payload