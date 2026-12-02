"""Pydantic contracts for persistent chat threads and long-term organization memory."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

MemoryCategory = Literal["semantic", "preference", "episodic"]
ChatRole = Literal["user", "assistant"]


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


class ThreadMessageRecord(BaseModel):
    """Persisted conversational turn including optional structured agent output."""

    message_id: str
    thread_id: str
    role: ChatRole
    content: str
    created_at: str = Field(default_factory=utc_now_iso)
    mode: Literal["invoke_agent", "direct_answer", "clarify"] | None = None
    routing_reasoning: str | None = None
    invoked_agent: str | None = None
    tool_suite: str | None = None
    agent_run: dict[str, Any] | None = None
    total_tokens: int | None = None
    cache_read_tokens: int | None = None
    total_ai_credits: float | None = None
    total_latency_ms: float | None = None
    warnings: list[str] = Field(default_factory=list)


class ChatThreadSummary(BaseModel):
    """Lightweight sidebar summary of a multi-agent conversation thread."""

    thread_id: str
    namespace: str
    title: str
    created_at: str
    updated_at: str
    message_count: int = 0
    tool_suites: list[str] = Field(default_factory=list)
    invoked_agents: list[str] = Field(default_factory=list)


class ChatThreadDetail(ChatThreadSummary):
    """Full thread summary paired with chronological message history."""

    messages: list[ThreadMessageRecord] = Field(default_factory=list)


class MemoryRecord(BaseModel):
    """Durable long-term organization/user memory item (CoALA taxonomy)."""

    memory_id: str
    namespace: str
    memory_key: str = Field(min_length=2, max_length=120)
    category: MemoryCategory
    content: str = Field(min_length=3, max_length=800)
    source_thread_id: str | None = None
    source_agent: str | None = None
    confidence: float = Field(default=0.9, ge=0.0, le=1.0)
    created_at: str = Field(default_factory=utc_now_iso)
    updated_at: str = Field(default_factory=utc_now_iso)


class MemoryUpsertInput(BaseModel):
    """Payload to create or update a long-term memory entry by canonical key."""

    memory_key: str = Field(min_length=2, max_length=120)
    category: MemoryCategory = "semantic"
    content: str = Field(min_length=3, max_length=800)
    confidence: float = Field(default=0.95, ge=0.0, le=1.0)
    source_thread_id: str | None = None
    source_agent: str | None = None
