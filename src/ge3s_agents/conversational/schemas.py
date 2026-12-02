"""Pydantic contracts for the GE3S AI conversational assistant layer."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from ge3s_agents.orchestration.state import RunEnvelope

ChatRole = Literal["user", "assistant"]
RoutingMode = Literal["invoke_agent", "direct_answer", "clarify"]


class ChatMessage(BaseModel):
    """Single message turn in the GE3S AI conversational thread."""

    role: ChatRole
    content: str = Field(min_length=1, max_length=8000)


class ChatRequest(BaseModel):
    """Conversational prompt submitted to GE3S AI."""

    message: str = Field(min_length=1, max_length=6000)
    history: list[ChatMessage] = Field(default_factory=list, max_length=20)
    preferred_agent: str | None = Field(
        default=None,
        description="Optional explicit canonical agent name to target.",
    )


class ChatResponse(BaseModel):
    """Conversational answer paired with any invoked task-specific agent output."""

    reply: str
    mode: RoutingMode
    routing_reasoning: str
    invoked_agent: str | None = None
    tool_suite: str | None = None
    agent_run: RunEnvelope | None = None
    router_tokens: int = Field(default=0, ge=0)
    total_tokens: int = Field(default=0, ge=0)
    total_ai_credits: float = Field(default=0.0, ge=0.0)
    total_latency_ms: float = Field(default=0.0, ge=0.0)
    warnings: list[str] = Field(default_factory=list)
