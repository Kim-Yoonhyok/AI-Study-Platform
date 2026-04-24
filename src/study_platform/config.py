"""Centralized settings loaded from environment / .env."""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Core
    database_url: str = Field(default="postgresql+psycopg://study:study@localhost:5432/study")
    redis_url: str = Field(default="redis://localhost:6379/0")

    # Auth
    api_key: str = Field(default="dev-local-key-change-me")

    # Object storage
    s3_endpoint: str = Field(default="http://localhost:9000")
    s3_bucket: str = Field(default="study-platform")
    s3_access_key: str = Field(default="minioadmin")
    s3_secret_key: str = Field(default="minioadmin")
    s3_region: str = Field(default="us-east-1")

    # LLM
    anthropic_api_key: str = Field(default="")
    anthropic_model: str = Field(default="claude-sonnet-4-5-20250929")

    # Embeddings / rerank
    embedding_provider: str = Field(default="voyage")  # voyage | openai
    voyage_api_key: str = Field(default="")
    voyage_embed_model: str = Field(default="voyage-3")
    voyage_rerank_model: str = Field(default="rerank-2")
    openai_api_key: str = Field(default="")

    # Ingestion
    marker_mode: str = Field(default="local")  # local | mathpix | disabled
    mathpix_app_id: str = Field(default="")
    mathpix_app_key: str = Field(default="")
    whisper_model: str = Field(default="small")

    # App
    app_env: str = Field(default="development")
    log_level: str = Field(default="INFO")

    # Derived
    embedding_dim: int = 1024  # voyage-3 = 1024


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
