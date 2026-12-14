"""Application settings loaded from the environment.

Secrets are wrapped in ``SecretStr`` so accidental logging cannot reveal them.
The LLM key is validated when the settings are first loaded; the API cannot run
without it because every generation endpoint depends on the provider.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_version: str = "0.1.0"

    llm_base_url: str = "https://api.openai.com/v1"
    llm_api_key: SecretStr | None = None
    llm_model: str = "gpt-4o-mini"
    llm_temperature: float = 0.7
    llm_max_tokens: int = 4096
    llm_timeout_seconds: int = 60
    llm_max_retries: int = 2

    max_article_chars: int = 8000
    max_input_chars: int = 100_000
    scrape_timeout_seconds: int = 10
    max_scrape_bytes: int = 2_000_000

    allowed_origins: str = "http://localhost:5173"
    rate_limit_requests: int = 10
    rate_limit_window_seconds: int = 600
    max_request_bytes: int = 1_000_000
    llm_concurrency: int = 4
    llm_concurrency_timeout_seconds: float = 5.0

    @property
    def origins(self) -> list[str]:
        return [origin.strip() for origin in self.allowed_origins.split(",") if origin.strip()]

    @property
    def llm_configured(self) -> bool:
        return self.llm_api_key is not None and bool(self.llm_api_key.get_secret_value().strip())


@lru_cache
def get_settings() -> Settings:
    """Load and cache settings, failing loudly when the secret is missing."""

    settings = Settings()
    if not settings.llm_configured:
        raise RuntimeError(
            "LLM_API_KEY is not set. Copy backend/.env.example to backend/.env "
            "and add your OpenAI-compatible API key, then restart the server."
        )
    return settings
