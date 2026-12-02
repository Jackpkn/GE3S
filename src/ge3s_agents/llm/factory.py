"""Factory resolving the configured LLM provider."""

from __future__ import annotations

from ge3s_agents.core.config import Settings
from ge3s_agents.core.exceptions import ProviderConfigError
from ge3s_agents.llm.anthropic_client import AnthropicLLMProvider
from ge3s_agents.llm.base import LLMProvider
from ge3s_agents.llm.bedrock import BedrockLLMProvider


def create_llm_provider(settings: Settings) -> LLMProvider:
    """Instantiate the active LLM backend from application settings."""
    if settings.ge3s_llm_provider == "bedrock":
        return BedrockLLMProvider(settings)
    if settings.ge3s_llm_provider == "anthropic":
        return AnthropicLLMProvider(settings)
    raise ProviderConfigError(f"Unsupported LLM provider: {settings.ge3s_llm_provider}")
