"""Tests for application configuration and settings validation."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from app.config import Settings


def test_default_settings() -> None:
    """Verify default settings values and path resolutions."""
    cfg = Settings()
    assert cfg.ENVIRONMENT in ["development", "testing", "production"]
    assert cfg.APP_PORT == 8000
    assert cfg.MAX_BATCH_RESUMES == 200
    assert cfg.MAX_UPLOAD_FILE_SIZE_MB == 10
    assert isinstance(cfg.PROJECT_ROOT, Path)
    assert cfg.data_dir.exists()


def test_cors_origins_parsing() -> None:
    """Verify CORS origins string parsing."""
    cfg = Settings(CORS_ORIGINS='["http://example.com", "http://app.local"]')  # type: ignore[arg-type]
    assert "http://example.com" in cfg.CORS_ORIGINS
    assert "http://app.local" in cfg.CORS_ORIGINS

    cfg2 = Settings(CORS_ORIGINS="http://alpha.com, http://beta.com")  # type: ignore[arg-type]
    assert "http://alpha.com" in cfg2.CORS_ORIGINS
    assert "http://beta.com" in cfg2.CORS_ORIGINS


def test_invalid_port_validation() -> None:
    """Verify invalid port values are rejected by pydantic."""
    with pytest.raises(ValidationError):
        Settings(APP_PORT=999999)

    with pytest.raises(ValidationError):
        Settings(APP_PORT=0)


def test_invalid_limits() -> None:
    """Verify out-of-range batch limits are rejected."""
    with pytest.raises(ValidationError):
        Settings(MAX_BATCH_RESUMES=0)

    with pytest.raises(ValidationError):
        Settings(MAX_UPLOAD_FILE_SIZE_MB=0)


@pytest.mark.parametrize("key", ["", "short", "x-secret-key-change-in-production-1234567890"])
def test_production_refuses_a_missing_or_default_secret(key: str) -> None:
    with pytest.raises(ValidationError, match="JWT_SECRET_KEY"):
        Settings(ENVIRONMENT="production", JWT_SECRET_KEY=key)


def test_development_generates_one_private_secret() -> None:
    first, second = Settings(), Settings()
    assert len(first.JWT_SECRET_KEY) == 64
    assert first.JWT_SECRET_KEY == second.JWT_SECRET_KEY
    assert (first.data_dir / "jwt_secret").stat().st_mode & 0o077 == 0
