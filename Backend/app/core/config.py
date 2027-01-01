import json

from functools import lru_cache
from typing import Annotated

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict
from sqlalchemy.engine import URL

from app.core.ai_config import AISettings, get_ai_settings


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    APP_NAME: str = "LEASYT API"
    APP_VERSION: str = "0.1.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False

    # Comma-separated string or JSON list of allowed frontend origins
    CORS_ORIGINS: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:5173"]
    )

    # MySQL connection settings (no default credentials)
    DB_HOST: str = "localhost"
    DB_PORT: int = 3306
    DB_USER: str = ""
    DB_PASSWORD: str = ""
    DB_NAME: str = ""

    # Optional full connection URL override (e.g., for Render or managed MySQL)
    DATABASE_URL: str | None = None
    DB_SSL_CA: str | None = None

    # JWT authentication settings (secret must be provided via environment)
    JWT_SECRET_KEY: str | None = None
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=30, gt=0)

    # Initial database seeding configuration
    INITIAL_ADMIN_FULL_NAME: str | None = None
    INITIAL_ADMIN_EMAIL: str | None = None
    INITIAL_ADMIN_PASSWORD: str | None = None

    INITIAL_WAREHOUSE_NAME: str | None = None
    INITIAL_WAREHOUSE_CODE: str | None = None
    INITIAL_WAREHOUSE_ADDRESS: str | None = None
    INITIAL_WAREHOUSE_LOCALITY: str | None = None
    INITIAL_WAREHOUSE_CITY: str | None = None
    INITIAL_WAREHOUSE_STATE: str | None = None
    INITIAL_WAREHOUSE_POSTAL_CODE: str | None = None

    # Phase 6 Batch 1: Local AI & RAG configuration (single cached source of truth)
    ai: AISettings = Field(default_factory=get_ai_settings)

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: str | list[str]) -> list[str]:
        if isinstance(value, str):
            value = value.strip()

            if value.startswith("["):
                parsed = json.loads(value)
                if not isinstance(parsed, list) or not all(
                    isinstance(origin, str) for origin in parsed
                ):
                    raise ValueError("CORS_ORIGINS must be a list of strings")
                return [origin.strip() for origin in parsed if origin.strip()]

            return [origin.strip() for origin in value.split(",") if origin.strip()]

        return value

    @property
    def sqlalchemy_connect_args(self) -> dict[str, str | bool]:
        """Return verified TLS settings for remote MySQL connections."""
        if not self.DB_SSL_CA:
            return {}
        return {
            "ssl_ca": self.DB_SSL_CA,
            "ssl_verify_cert": True,
            "ssl_verify_identity": True,
        }

    @property
    def sqlalchemy_database_url(self) -> str | URL:
        """Return the SQLAlchemy MySQL connection URL."""
        if self.DATABASE_URL:
            return self.DATABASE_URL

        return URL.create(
            drivername="mysql+pymysql",
            username=self.DB_USER,
            password=self.DB_PASSWORD,
            host=self.DB_HOST,
            port=self.DB_PORT,
            database=self.DB_NAME,
        )


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()


__all__ = ["AISettings", "Settings", "get_ai_settings", "get_settings"]
