"""Application configuration module using pydantic-settings."""

import os
import secrets
from pathlib import Path
from typing import Literal, Self

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent.parent
MIN_SECRET_LENGTH = 32


class Settings(BaseSettings):
    """Application settings validated at runtime."""

    model_config = SettingsConfigDict(
        hide_input_in_errors=True,
        env_file=os.environ.get("ENV_FILE", str(ROOT / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Core environment
    ENVIRONMENT: Literal["development", "testing", "production"] = "development"
    DEBUG: bool = False
    APP_HOST: str = "0.0.0.0"
    APP_PORT: int = Field(default=8000, ge=1, le=65535)

    # CORS origins
    CORS_ORIGINS: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    # Paths (Dynamically resolved relative to project root, no hardcoded absolute paths)
    PROJECT_ROOT: Path = ROOT
    DATA_DIR_NAME: str = "data"

    # Database
    DATABASE_URL: str = "sqlite+aiosqlite:///data/recruit_lens.db"

    # Authentication & JWT
    JWT_SECRET_KEY: str = Field(
        default="",
        description="Signs sessions and download links. Required in production.",
    )
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=60, ge=5, le=1440)
    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(default=7, ge=1, le=30)

    # LLM Settings (Free Tier / Self-Hosted)
    # Resumes stay on this computer unless "groq" is chosen here and a key is set.
    LLM_PROVIDER: Literal["ollama", "groq", "off"] = "ollama"
    GROQ_API_KEY: str = Field(default="", description="Optional Groq API key")
    GROQ_MODEL: str = "qwen/qwen3.8-27b"
    GROQ_FALLBACK_MODEL: str = "openai/gpt-oss-120b"
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "llama3.2:3b"
    LLM_CACHE_ENABLED: bool = True
    OLLAMA_TIMEOUT_SECONDS: float = Field(default=180.0, ge=5.0, le=1200.0)
    LLM_REQUEST_TIMEOUT_SECONDS: float = Field(default=20.0, ge=1.0, le=120.0)
    LLM_MAX_RETRIES: int = Field(default=3, ge=0, le=5)

    # Logging
    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    LOG_FORMAT: Literal["json", "text"] = "json"

    # Performance & Concurrency Limits
    MAX_BATCH_RESUMES: int = Field(default=200, ge=1, le=1000)
    MAX_UPLOAD_FILE_SIZE_MB: int = Field(default=10, ge=1, le=100)

    # Retrieval & Embeddings Configuration
    EMBEDDING_MODEL: Literal["minilm", "bge-small"] = "minilm"

    # Storage Abstraction
    STORAGE_BACKEND: Literal["local", "supabase"] = "local"
    SUPABASE_URL: str = Field(default="", description="Supabase project URL")
    SUPABASE_KEY: str = Field(default="", description="Supabase anon/service-role API key")
    SUPABASE_STORAGE_BUCKET: str = "resumes"
    SUPABASE_DATABASE_URL: str = Field(
        default="", description="Optional Supabase Postgres connection string"
    )

    # Your own mail server. Sending is off until a server and a sender address are set.
    SMTP_HOST: str = ""
    SMTP_PORT: int = Field(default=587, ge=1, le=65535)
    SMTP_SECURITY: Literal["starttls", "ssl", "none"] = "starttls"
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = ""

    # Resumes are checked by a worker. It runs inside the app unless it is started on its own
    # with: python -m app.worker
    WORKER_IN_APP: bool = True

    # Candidates are erased this many days after upload. 0 keeps them until someone deletes them.
    RETENTION_DAYS: int = Field(default=0, ge=0, le=3650)

    # Security & Policies
    LOGIN_MAX_FAILED_ATTEMPTS: int = 5
    LOGIN_LOCKOUT_MINUTES: int = 15
    DAILY_EMAIL_CAP: int = Field(default=50, ge=1, le=1000)
    DAILY_TOKEN_BUDGET: int = Field(default=50000, ge=1000, le=1000000)

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: object) -> object:
        """Parse CORS origins if provided as comma-separated string."""
        if isinstance(value, str):
            value = value.strip()
            if value.startswith("[") and value.endswith("]"):
                import json

                try:
                    return json.loads(value)
                except Exception:
                    pass
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @model_validator(mode="after")
    def require_signing_secret(self) -> Self:
        """Production needs its own secret; elsewhere one is generated once and kept in data_dir."""
        key = self.JWT_SECRET_KEY
        if self.ENVIRONMENT == "production":
            # "change-in-production" was part of the key this project used to ship with.
            if len(key) < MIN_SECRET_LENGTH or "change-in-production" in key:
                raise ValueError(
                    "Set JWT_SECRET_KEY to a random value of at least 32 characters, "
                    "for example from: openssl rand -hex 32"
                )
        elif not key:
            path = self.data_dir / "jwt_secret"
            try:
                fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(fd, "w") as f:
                    f.write(secrets.token_hex(32))
            except FileExistsError:
                pass
            self.JWT_SECRET_KEY = path.read_text().strip()
        return self

    @property
    def can_send_email(self) -> bool:
        return bool(self.SMTP_HOST and self.SMTP_FROM)

    @property
    def data_dir(self) -> Path:
        """Resolve absolute data directory dynamically from project root."""
        path = self.PROJECT_ROOT / self.DATA_DIR_NAME
        path.mkdir(parents=True, exist_ok=True)
        return path


# Singleton settings instance
settings = Settings()
