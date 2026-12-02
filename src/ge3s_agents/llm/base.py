"""Shared LLM provider protocol and normalized response/usage DTOs."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Literal, Protocol

from pydantic import BaseModel, Field, computed_field

ModelTier = Literal["standard", "fast"]


class TokenUsage(BaseModel):
    """Normalized token accounting across Bedrock and Anthropic providers."""

    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    cache_read_tokens: int = Field(default=0, ge=0)
    cache_write_tokens: int = Field(default=0, ge=0)

    @computed_field
    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens

    def __add__(self, other: TokenUsage) -> TokenUsage:
        return TokenUsage(
            input_tokens=self.input_tokens + other.input_tokens,
            output_tokens=self.output_tokens + other.output_tokens,
            cache_read_tokens=self.cache_read_tokens + other.cache_read_tokens,
            cache_write_tokens=self.cache_write_tokens + other.cache_write_tokens,
        )


class LLMResult[T: BaseModel](BaseModel):
    """Typed result returned by any LLM provider call."""

    parsed: T
    usage: TokenUsage
    model_id: str
    provider: str
    latency_ms: float = Field(ge=0.0)


class StreamChunk(BaseModel):
    """Single incremental token delta or final usage summary from stream_text."""

    delta: str = ""
    usage: TokenUsage | None = None
    model_id: str | None = None
    done: bool = False


class LLMProvider(Protocol):
    """Unified async interface implemented by all model backends."""

    provider_name: str

    def resolve_model(self, tier: ModelTier = "standard") -> str:
        """Resolve concrete model ID for a logical capability tier."""
        ...

    async def generate_structured[T: BaseModel](
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[T],
        tier: ModelTier = "standard",
        max_tokens: int = 2048,
        temperature: float = 0.0,
        cacheable_context: str | None = None,
        enable_cache: bool = True,
    ) -> LLMResult[T]:
        """Invoke the LLM and return a validated Pydantic model + usage telemetry."""
        ...

    def stream_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        tier: ModelTier = "fast",
        max_tokens: int = 1536,
        temperature: float = 0.0,
        cacheable_context: str | None = None,
        enable_cache: bool = True,
    ) -> AsyncIterator[StreamChunk]:
        """Stream incremental Markdown/text deltas followed by final usage."""
        ...
