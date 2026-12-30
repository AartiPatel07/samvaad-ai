"""Application settings, loaded from environment variables and the .env file."""

from functools import lru_cache
from pathlib import Path
from typing import Literal, Self
from uuid import UUID

from pydantic import (
    AliasChoices,
    Field,
    SecretStr,
    field_validator,
    model_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Typed and validated configuration for Samvaad AI."""

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8-sig",
        extra="ignore",
    )

    gemini_api_key: SecretStr = Field(
        validation_alias=AliasChoices("GEMINI_API_KEY", "GOOGLE_API_KEY"),
    )
    gemini_model: str = Field(default="gemini-3.5-flash-lite", min_length=1)
    request_timeout_seconds: float = Field(default=30.0, gt=0)
    max_retries: int = Field(default=2, ge=0, le=5)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    # Ingestion
    embedding_model: str = Field(default="gemini-embedding-001", min_length=1)
    embedding_dimensions: int = Field(default=768, ge=128, le=3072)
    chunk_size: int = Field(default=1000, ge=100, le=4000)
    chunk_overlap: int = Field(default=150, ge=0)
    max_pdf_mb: float = Field(default=10.0, gt=0)
    max_chunks: int = Field(default=300, gt=0)
    # Vercel rejects request bodies above 4.5 MB.
    max_upload_mb: float = Field(default=4.0, gt=0, le=4.5)

    # Database (optional until you save or search)
    supabase_url: str | None = None
    supabase_secret_key: SecretStr | None = None
    # Safe to show in a browser. The API uses it together with the user's token.
    supabase_publishable_key: str | None = None
    top_k: int = Field(default=4, ge=1, le=20)
    # Owner used by the command line scripts. Must be a real user id after
    # sql/002_auth.sql is applied.
    local_owner_id: UUID = UUID("00000000-0000-0000-0000-000000000001")

    @field_validator("gemini_api_key")
    @classmethod
    def api_key_must_not_be_blank(cls, value: SecretStr) -> SecretStr:
        """Reject an empty key, such as an unfilled `GEMINI_API_KEY=` line."""
        if not value.get_secret_value().strip():
            raise ValueError("GEMINI_API_KEY is empty. Add your key to the .env file.")
        return value

    @model_validator(mode="after")
    def overlap_must_be_smaller_than_chunk(self) -> Self:
        """An overlap as large as the chunk would never move forward."""
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("CHUNK_OVERLAP must be smaller than CHUNK_SIZE.")
        return self


@lru_cache
def get_settings() -> Settings:
    """Return the settings, reading the environment only on the first call."""
    return Settings()
