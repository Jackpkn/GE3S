"""Typed application configuration loaded via pydantic-settings."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEV_DEFAULT_API_KEY = "dev-ge3s-local-key"


class Settings(BaseSettings):
    """Application settings with strict typing and fail-closed production checks."""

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
    ge3s_host: str = "0.0.0.0"
    ge3s_port: int = Field(default=8000, ge=1, le=65535)

    # API-key auth for GE3S AI conversational layer calls (comma-separated)
    ge3s_api_keys: str = _DEV_DEFAULT_API_KEY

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

    # Pluggable external data & pricing overrides
    ge3s_ef_catalog_path: str | None = None
    ge3s_esg_framework_path: str | None = None
    ge3s_climate_scenarios_path: str | None = None
    ge3s_regulatory_feed_path: str | None = None
    ge3s_materials_catalog_path: str | None = None
    ge3s_pricing_config_path: str | None = None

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

    @model_validator(mode="after")
    def _enforce_production_security(self) -> Settings:
        if self.ge3s_environment in ("staging", "production"):
            keys = self.parsed_api_keys
            if not keys or _DEV_DEFAULT_API_KEY in keys:
                raise ValueError(
                    "GE3S_API_KEYS must be explicitly configured with non-default secrets "
                    f"when GE3S_ENVIRONMENT={self.ge3s_environment}."
                )
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings singleton."""
    return Settings()
