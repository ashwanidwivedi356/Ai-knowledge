"""Application settings, loaded from environment variables / a .env file."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    # --- General ---
    app_name: str = "AI Knowledge & Decision Assistant"
    environment: Literal["development", "test", "production"] = "development"
    log_level: str = "INFO"

    # --- Database ---
    # SQLite works out of the box for local development; docker-compose uses PostgreSQL.
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'data' / 'app.db').as_posix()}"
    auto_create_tables: bool = True

    # --- Auth ---
    jwt_secret_key: str = Field(default="change-me-in-env", min_length=8)
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 8

    # --- URLs / CORS ---
    frontend_url: str = "http://localhost:5173"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # --- File storage (private; never served over HTTP) ---
    storage_dir: Path = BACKEND_DIR / "data" / "uploads"

    # --- Knowledge base limits (mandatory per assignment) ---
    max_documents_per_org: int = 10
    max_pages_per_pdf: int = 20
    max_pdf_size_mb: int = 10

    # --- Chunking ---
    chunk_size_chars: int = 900
    chunk_overlap_chars: int = 150

    # --- LLM / embeddings ---
    # "openai" = real LLM (falls back to "local" per step if the API fails).
    # "local"  = deterministic heuristic model; offline, used by the automated tests.
    llm_provider: Literal["openai", "local"] = "openai"
    openai_api_key: str = ""
    openai_chat_model: str = "gpt-4o-mini"
    openai_embedding_model: str = "text-embedding-3-small"
    llm_timeout_seconds: float = 45.0
    # "openai" for production quality; "local" is a deterministic hashing embedder
    # used by the automated tests (no network, no API key).
    embedding_provider: Literal["openai", "local"] = "openai"

    # --- Public assistant ---
    max_question_chars: int = 1000
    ask_rate_limit_per_minute: int = 30

    # --- Retrieval ---
    retrieval_top_k: int = 6
    # Minimum cosine similarity for a chunk to count as relevant evidence.
    # Calibrated for text-embedding-3-small; the local embedder uses its own value.
    min_vector_score: float = 0.28
    min_vector_score_local: float = 0.12
    # Minimum share of the question's content words that must appear in a chunk
    # for keyword evidence alone to count as relevant.
    min_keyword_coverage: float = 0.5

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def max_pdf_size_bytes(self) -> int:
        return self.max_pdf_size_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()
