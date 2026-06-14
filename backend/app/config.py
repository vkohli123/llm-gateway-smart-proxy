from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration for the LLM Gateway."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "LLM Gateway / Smart Proxy"
    environment: str = "dev"

    # Security: comma-separated keys accepted by the gateway itself.
    # Empty means local dev mode, where any key is accepted and normalized to dev-key.
    gateway_api_keys: str = ""

    # Provider order is the failover order. Keep mock last for a free local demo.
    provider_order: str = "mock-primary,mock-unreliable,mock-backup,groq,openai,anthropic"
    provider_timeout_seconds: float = 25.0

    # Provider API keys. Leave empty to skip that provider.
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_default_model: str = "gpt-4.1-mini"

    groq_api_key: str = ""
    groq_base_url: str = "https://api.groq.com/openai/v1"
    groq_default_model: str = "llama-3.3-70b-versatile"

    anthropic_api_key: str = ""
    anthropic_base_url: str = "https://api.anthropic.com"
    anthropic_default_model: str = "claude-sonnet-4-5"
    anthropic_version: str = "2023-06-01"

    # Cache. Uses SQLite + local hashed embeddings by default.
    enable_semantic_cache: bool = True
    semantic_cache_threshold: float = 0.88
    semantic_cache_max_candidates: int = 500
    cache_only_temperature_lte: float = 0.2
    embedding_dimensions: int = 384

    # Token-aware rate limiting and budgets.
    tokens_per_minute_per_key: int = 80_000
    tokens_per_day_per_key: int = 1_000_000
    dollars_per_day_per_key: float = 10.0

    # SQLite file. For production, swap this with Postgres/Redis modules.
    sqlite_path: str = "./gateway.db"

    # Rough default prices per 1M tokens for demo cost accounting.
    # Override with real values for your selected models.
    mock_input_price_per_million: float = 2.0
    mock_output_price_per_million: float = 10.0
    openai_input_price_per_million: float = 0.40
    openai_output_price_per_million: float = 1.60
    groq_input_price_per_million: float = 0.59
    groq_output_price_per_million: float = 0.79
    anthropic_input_price_per_million: float = 3.00
    anthropic_output_price_per_million: float = 15.00

    @property
    def accepted_gateway_keys(self) -> set[str]:
        return {k.strip() for k in self.gateway_api_keys.split(",") if k.strip()}

    @property
    def provider_names(self) -> list[str]:
        return [p.strip().lower() for p in self.provider_order.split(",") if p.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
