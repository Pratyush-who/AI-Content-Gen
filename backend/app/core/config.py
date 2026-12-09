"""Shared backend configuration conventions.

Values are loaded from environment variables (see root `.env.example`).
"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file="../.env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    echo_env: str = "development"
    echo_log_level: str = "INFO"
    echo_api_host: str = "0.0.0.0"
    echo_api_port: int = 8000
    echo_cors_origins: str = "http://localhost:3000"
    echo_token_encryption_key: str = ""

    database_url: str = "postgresql+psycopg://echo:echo_local_dev@localhost:5432/echo"
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/1"

    x_client_id: str = ""
    x_client_secret: str = ""
    x_redirect_uri: str = "http://localhost:8000/api/integrations/x/callback"
    x_api_base_url: str = "https://api.x.com/2"
    x_authorize_url: str = "https://x.com/i/oauth2/authorize"
    x_use_mock_publisher: bool = True

    echo_llm_provider: str = "mock"
    echo_llm_model: str = "gpt-4.1"
    echo_embedding_model: str = "text-embedding-3-small"
    openai_api_key: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
