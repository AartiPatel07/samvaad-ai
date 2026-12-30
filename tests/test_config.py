"""Tests for application settings. They never read your real .env file."""

import pytest
from pydantic import ValidationError

from app.config import Settings

VARIABLES = (
    "GEMINI_API_KEY",
    "GOOGLE_API_KEY",
    "GEMINI_MODEL",
    "REQUEST_TIMEOUT_SECONDS",
    "MAX_RETRIES",
    "LOG_LEVEL",
    "EMBEDDING_MODEL",
    "EMBEDDING_DIMENSIONS",
    "CHUNK_SIZE",
    "CHUNK_OVERLAP",
    "MAX_PDF_MB",
    "MAX_CHUNKS",
    "MAX_UPLOAD_MB",
    "SUPABASE_URL",
    "SUPABASE_SECRET_KEY",
    "SUPABASE_PUBLISHABLE_KEY",
    "TOP_K",
    "LOCAL_OWNER_ID",
)


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove related variables so each test starts from a known state."""
    for name in VARIABLES:
        monkeypatch.delenv(name, raising=False)


def load_settings() -> Settings:
    return Settings(_env_file=None)


def test_defaults_are_applied(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    settings = load_settings()
    assert settings.gemini_model == "gemini-3.5-flash-lite"
    assert settings.max_retries == 2


def test_google_api_key_is_accepted(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key")
    assert load_settings().gemini_api_key.get_secret_value() == "test-key"


def test_missing_key_fails() -> None:
    with pytest.raises(ValidationError):
        load_settings()


def test_blank_key_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "   ")
    with pytest.raises(ValidationError):
        load_settings()


def test_invalid_timeout_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("REQUEST_TIMEOUT_SECONDS", "0")
    with pytest.raises(ValidationError):
        load_settings()


def test_key_is_hidden_when_printed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    assert "test-key" not in repr(load_settings())


def test_overlap_must_be_smaller_than_chunk(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("CHUNK_SIZE", "200")
    monkeypatch.setenv("CHUNK_OVERLAP", "200")
    with pytest.raises(ValidationError):
        load_settings()
