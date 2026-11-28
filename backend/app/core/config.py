from __future__ import annotations

import json
from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application runtime configuration loaded strictly from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_env: str = Field(default="development")
    database_path: str = Field(default="./banking.db")
    jwt_secret_key: str = Field(..., min_length=1)
    jwt_algorithm: str = Field(default="HS256")
    jwt_access_token_expire_seconds: int = Field(default=3600, ge=1)
    bcrypt_rounds: int = Field(default=12, ge=4, le=31)
    cors_origins: str = Field(default="http://localhost:3000,http://localhost:5173")

    bootstrap_admin_email: str | None = Field(default=None)
    bootstrap_admin_password: str | None = Field(default=None)
    bootstrap_admin_name: str = Field(default="System Administrator")

    @field_validator("jwt_secret_key")
    @classmethod
    def validate_jwt_secret_key(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("JWT_SECRET_KEY must not be empty or whitespace.")
        return stripped

    @field_validator("database_path")
    @classmethod
    def validate_database_path(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("DATABASE_PATH must not be empty.")
        return stripped

    @property
    def cors_origins_list(self) -> list[str]:
        raw = self.cors_origins.strip()
        if not raw:
            return []
        if raw.startswith("["):
            parsed = json.loads(raw)
            if isinstance(parsed, list):
                return [str(item).strip() for item in parsed if str(item).strip()]
        return [origin.strip() for origin in raw.split(",") if origin.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance (validates required env vars on boot)."""
    return Settings()
