"""Typed application configuration loaded via pydantic-settings."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings with strict typing and safe defaults."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
    )

    project_name: str = "GE3S AI Agents Service"
    api_v1_prefix: str = "/api/v1"
    ge3s_environment: Literal["development", "staging", "production"] = "development"
    ge3s_debug: bool = False
    ge3s_log_level: str = "INFO"

    # API-key auth for GE3S AI conversational layer calls (comma-separated)
    ge3s_api_keys: str = "dev-ge3s-local-key"

    # LLM Provider routing
    ge3s_llm_provider: Literal["bedrock", "anthropic"] = "bedrock"

    # Amazon Bedrock settings
    aws_region: str = "ap-south-1"
    aws_bearer_token_bedrock: SecretStr | None = None
    ge3s_bedrock_model_id: str = "openai.gpt-oss-120b-1:0"
    ge3s_bedrock_fast_model_id: str = "openai.gpt-oss-120b-1:0"

    # Direct Anthropic API settings
    anthropic_api_key: SecretStr | None = None
    ge3s_anthropic_model_id: str = "claude-sonnet-4-6"
    ge3s_anthropic_fast_model_id: str = "claude-haiku-4-5-20251001"

    # Orchestration & persistence
    ge3s_audit_db_path: str = "./ge3s_runs.db"
    ge3s_max_retries: int = Field(default=3, ge=1, le=6)
    ge3s_request_timeout_seconds: float = Field(default=60.0, gt=0.0)

    @property
    def parsed_api_keys(self) -> list[str]:
        return [key.strip() for key in self.ge3s_api_keys.split(",") if key.strip()]

    @property
    def use_json_logs(self) -> bool:
        return self.ge3s_environment != "development"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings singleton."""
    return Settings()
