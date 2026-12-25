from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.ai_config import AISettings
from app.core.config import Settings, get_settings


def test_existing_settings_preserved_and_single_ai_source() -> None:
    get_settings.cache_clear()
    settings = Settings(
        _env_file=None,
        CORS_ORIGINS="http://localhost:5173, https://leasyt.example.com",
        DB_HOST="db.internal",
        DB_PORT=3306,
        DB_USER="leasyt",
        DB_PASSWORD="secret",
        DB_NAME="leasyt_db",
        JWT_SECRET_KEY="jwt-test-secret",
    )
    assert settings.APP_NAME == "LEASYT API"
    assert settings.APP_VERSION == "0.1.0"
    assert settings.CORS_ORIGINS == ["http://localhost:5173", "https://leasyt.example.com"]
    assert (
        settings.sqlalchemy_database_url.render_as_string(hide_password=False)
        == "mysql+pymysql://leasyt:secret@db.internal:3306/leasyt_db"
    )
    assert settings.JWT_ALGORITHM == "HS256"
    assert settings.ACCESS_TOKEN_EXPIRE_MINUTES == 30
    assert isinstance(settings.ai, AISettings)

    cached = get_settings()
    assert cached.ai is get_settings().ai


def test_ai_settings_defaults() -> None:
    settings = AISettings(_env_file=None)
    assert settings.AI_ENABLED is True
    assert settings.OLLAMA_BASE_URL == "http://localhost:11434"
    assert settings.AI_CHAT_MODEL == "qwen3:4b"
    assert settings.AI_COMPLEX_CHAT_MODEL == "qwen3:8b"
    assert settings.AI_FALLBACK_CHAT_MODEL == "qwen2.5:1.5b"
    assert settings.AI_ENABLE_CHAT_FALLBACK is True
    assert settings.AI_EMBEDDING_MODEL == "nomic-embed-text"
    assert settings.AI_THINKING_ENABLED is False
    assert settings.AI_TRUST_PROXY_HEADERS is False
    assert settings.AI_CUSTOMER_COLLECTION_NAME == "customer_safe"


def test_ai_settings_validation_rejects_bad_inputs() -> None:
    with pytest.raises(ValidationError):
        AISettings(_env_file=None, OLLAMA_BASE_URL="ftp://localhost:11434")

    with pytest.raises(ValidationError):
        AISettings(_env_file=None, AI_CHUNK_SIZE=300, AI_CHUNK_OVERLAP=300)

    with pytest.raises(ValidationError):
        AISettings(
            _env_file=None,
            AI_CUSTOMER_COLLECTION_NAME="shared",
            AI_INTERNAL_BUSINESS_COLLECTION_NAME="shared",
        )

    with pytest.raises(ValidationError):
        AISettings(_env_file=None, AI_CUSTOMER_COLLECTION_NAME="../escape")

    with pytest.raises(ValidationError):
        AISettings(_env_file=None, AI_TRUSTED_PROXY_IPS=["not-an-ip"])


def test_ai_settings_model_selection() -> None:
    settings = AISettings(_env_file=None)
    assert settings.select_chat_model("standard") == "qwen3:4b"
    assert settings.select_chat_model("complex") == "qwen3:8b"
    assert settings.select_chat_model("fallback") == "qwen2.5:1.5b"
