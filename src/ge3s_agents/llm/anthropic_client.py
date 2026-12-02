"""Direct Anthropic Claude SDK provider adapter using native messages.parse."""

from __future__ import annotations

import time

from anthropic import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    AsyncAnthropic,
    InternalServerError,
    RateLimitError,
)
from anthropic import AuthenticationError as AnthropicAuthError
from pydantic import BaseModel

from ge3s_agents.core.config import Settings
from ge3s_agents.core.exceptions import ProviderConfigError, ProviderTransientError
from ge3s_agents.llm.base import LLMResult, ModelTier, TokenUsage


class AnthropicLLMProvider:
    """Async adapter for direct Anthropic Claude API structured outputs."""

    provider_name = "anthropic"

    def __init__(self, settings: Settings) -> None:
        secret = settings.anthropic_api_key
        api_key = secret.get_secret_value() if secret else ""
        if not api_key:
            raise ProviderConfigError(
                "ANTHROPIC_API_KEY is required when GE3S_LLM_PROVIDER=anthropic."
            )
        self._standard_model = settings.ge3s_anthropic_model_id
        self._fast_model = settings.ge3s_anthropic_fast_model_id
        self._client = AsyncAnthropic(
            api_key=api_key,
            timeout=settings.ge3s_request_timeout_seconds,
            max_retries=0,
        )

    def resolve_model(self, tier: ModelTier = "standard") -> str:
        return self._fast_model if tier == "fast" else self._standard_model

    async def generate_structured[T: BaseModel](
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[T],
        tier: ModelTier = "standard",
        max_tokens: int = 2048,
        temperature: float = 0.0,
    ) -> LLMResult[T]:
        model_id = self.resolve_model(tier)
        start = time.perf_counter()

        try:
            response = await self._client.messages.parse(
                model=model_id,
                max_tokens=max_tokens,
                system=system_prompt,
                messages=[{"role": "user", "content": user_prompt}],
                output_format=response_model,
                extra_body={"temperature": temperature},
            )
        except (RateLimitError, APIConnectionError, APITimeoutError, InternalServerError) as exc:
            raise ProviderTransientError(f"Anthropic transient error: {exc}") from exc
        except (AnthropicAuthError, APIStatusError) as exc:
            raise ProviderConfigError(f"Anthropic API error: {exc}") from exc

        latency_ms = round((time.perf_counter() - start) * 1000, 2)
        if response.parsed_output is None:
            raise ProviderTransientError("Anthropic returned an empty parsed_output.")

        usage = TokenUsage(
            input_tokens=int(getattr(response.usage, "input_tokens", 0)),
            output_tokens=int(getattr(response.usage, "output_tokens", 0)),
            cache_read_tokens=int(getattr(response.usage, "cache_read_input_tokens", 0) or 0),
            cache_write_tokens=int(getattr(response.usage, "cache_creation_input_tokens", 0) or 0),
        )
        return LLMResult(
            parsed=response.parsed_output,
            usage=usage,
            model_id=model_id,
            provider=self.provider_name,
            latency_ms=latency_ms,
        )
