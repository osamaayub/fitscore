"""Settings from the environment. The app refuses to start with a missing or invalid value,
so a bad deploy fails loudly at boot instead of on a user's first request."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

Provider = Literal["groq", "gemini", "ollama", "anthropic", "openai"]

# Free first: Groq and Gemini have free API keys (no card), Ollama runs locally with no key at all.
DEFAULT_MODELS: dict[str, str] = {
    "groq": "openai/gpt-oss-120b",
    "gemini": "gemini-2.5-flash",
    "ollama": "qwen2.5:7b",
    "anthropic": "claude-haiku-5-5",
    "openai": "gpt-5-mini",
}
KEY_FOR: dict[str, str] = {"groq": "groq_api_key", "gemini": "google_api_key", "anthropic": "anthropic_api_key", "openai": "openai_api_key"}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = Field(description="postgresql://user:pass@host:5432/db (pgvector extension required)")

    llm_provider: Provider = "groq"
    llm_model: str | None = None
    anthropic_api_key: str | None = None
    openai_api_key: str | None = None
    groq_api_key: str | None = None
    google_api_key: str | None = None
    ollama_base_url: str = "http://localhost:11434"

    embedding_provider: Literal["fastembed", "ollama"] = "fastembed"  # both free and local
    embedding_model: str = "BAAI/bge-small-en-v1.5"  # with ollama use e.g. nomic-embed-text
    retrieve_k: int = Field(default=3, ge=1, le=8)

    daily_limit: int = Field(default=20, ge=1, description="New analyses per browser per day (cache hits are free)")
    ip_daily_limit: int = Field(default=30, ge=1, description="New analyses per IP per day (stops cookie rotation)")
    global_daily_limit: int = Field(default=300, ge=1, description="New analyses per day for the whole app (protects the free AI quota)")
    cors_origins: str = "http://localhost:3000"

    # Caller authentication with Vercel OIDC. All three set = only that Vercel project may call the API.
    # Unset (local dev, Docker) = any caller is accepted.
    oidc_issuer: str | None = None  # https://oidc.vercel.com/<team-slug>
    oidc_audience: str | None = None  # https://vercel.com/<team-slug>
    oidc_project: str | None = None  # frontend project name, e.g. fitscore

    @model_validator(mode="after")
    def _key_present(self) -> "Settings":
        field = KEY_FOR.get(self.llm_provider)
        if field and not getattr(self, field):
            raise ValueError(f"LLM_PROVIDER={self.llm_provider} needs {field.upper()} in the environment")
        return self

    @property
    def model(self) -> str:
        return self.llm_model or DEFAULT_MODELS[self.llm_provider]

    @property
    def psycopg_url(self) -> str:
        """Plain libpq URL for psycopg (strips a SQLAlchemy driver suffix if one was given)."""
        return self.database_url.replace("postgresql+psycopg://", "postgresql://")

    @property
    def sqlalchemy_url(self) -> str:
        return self.psycopg_url.replace("postgresql://", "postgresql+psycopg://", 1)


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
