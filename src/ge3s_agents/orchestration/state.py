"""Typed LangGraph state and API execution envelopes."""

from __future__ import annotations

from typing import Any, Literal, TypedDict

from pydantic import BaseModel, Field

from ge3s_agents.llm.base import TokenUsage


class RunTelemetry(BaseModel):
    """Execution telemetry returned per invocation for observability and billing."""

    provider: str
    model_id: str
    llm_calls: int = Field(default=0, ge=0)
    usage: TokenUsage = Field(default_factory=TokenUsage)
    cost_usd: float = Field(default=0.0, ge=0.0)
    ai_credits: float = Field(default=0.0, ge=0.0)
    latency_ms: float = Field(default=0.0, ge=0.0)
    pii_redactions: int = Field(default=0, ge=0)


class RunEnvelope(BaseModel):
    """Normalized orchestrator output returned to GE3S tools and GE3S AI."""

    run_id: str
    agent_name: str
    tool_suite: str
    status: Literal["succeeded", "failed"] = "succeeded"
    output: dict[str, Any]
    warnings: list[str] = Field(default_factory=list)
    telemetry: RunTelemetry


class OrchestratorState(TypedDict, total=False):
    """Shared state flowing through the LangGraph orchestration pipeline."""

    run_id: str
    agent_name: str
    tool_suite: str
    caller_id: str
    raw_payload: dict[str, Any]
    validated_payload: Any
    pii_redactions: int
    output: dict[str, Any]
    warnings: list[str]
    usage: dict[str, int]
    model_id: str
    provider: str
    llm_calls: int
    cost_usd: float
    ai_credits: float
    latency_ms: float
    started_at: float
