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
    thread_id: str | None = Field(
        default=None,
        description="Optional persisted thread ID; auto-created when omitted.",
    )
    history: list[ChatMessage] = Field(default_factory=list, max_length=20)
    preferred_agent: str | None = Field(
        default=None,
        description="Optional explicit canonical agent name to target.",
    )
    use_memory: bool = Field(
        default=True,
        description="Retrieve and update organization long-term memory across threads.",
    )


class ChatResponse(BaseModel):
    """Conversational answer paired with any invoked task-specific agent outputs."""

    reply: str
    mode: RoutingMode
    routing_reasoning: str
    thread_id: str | None = None
    invoked_agent: str | None = None
    tool_suite: str | None = None
    agent_run: RunEnvelope | None = None
    agent_runs: list[RunEnvelope] = Field(default_factory=list)
    schema_repairs: int = Field(default=0, ge=0)
    thread_compacted: bool = False
    router_tokens: int = Field(default=0, ge=0)
    total_tokens: int = Field(default=0, ge=0)
    cache_read_tokens: int = Field(default=0, ge=0)
    cache_write_tokens: int = Field(default=0, ge=0)
    total_ai_credits: float = Field(default=0.0, ge=0.0)
    total_latency_ms: float = Field(default=0.0, ge=0.0)
    memories_used: int = Field(default=0, ge=0)
    prompt_version: str | None = None
    warnings: list[str] = Field(default_factory=list)
