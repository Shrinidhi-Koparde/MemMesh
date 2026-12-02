"""Application configuration loaded strictly from environment variables."""

from functools import lru_cache
from typing import List

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed runtime settings with secure defaults and no hardcoded credentials."""

    model_config = SettingsConfigDict(
        env_file=(".env", "backend/.env", "../.env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "MemoryMesh"
    app_env: str = "development"
    debug: bool = False
    log_level: str = "INFO"

    # Database: empty by default in code; must be supplied via env/.env
    database_url: str = Field(
        default="",
        description="SQLAlchemy database URL (e.g. postgresql+psycopg://user:pass@localhost:5432/memorymesh)",
    )
    db_pool_size: int = 10
    db_max_overflow: int = 20

    # JWT Security
    jwt_secret_key: str = Field(
        default="",
        description="HMAC secret for JWT signing. Must be >= 32 chars in production.",
    )
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60

    # CORS
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Rate Limiting
    auth_rate_limit_per_minute: int = 10
    api_rate_limit_per_minute: int = 120

    # Optional LLM settings
    llm_provider: str = "none"  # none | openai | gemini
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.0-flash"

    # Graph traversal bounds
    graph_max_depth: int = 3
    graph_max_seeds: int = 10
    graph_max_nodes: int = 100

    @field_validator("app_env")
    @classmethod
    def validate_env(cls, v: str) -> str:
        allowed = {"development", "test", "staging", "production"}
        val = v.lower().strip()
        if val not in allowed:
            raise ValueError(f"APP_ENV must be one of {sorted(allowed)}")
        return val

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
