"""Typed schemas for agent evaluation datasets and summary reports."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class EvalCase(BaseModel):
    """Single anonymised benchmark test case."""

    case_id: str
    agent_name: str
    description: str
    payload: dict[str, Any]
    expected: dict[str, Any] = Field(default_factory=dict)


class CaseOutcome(BaseModel):
    """Evaluation result for one benchmark case."""

    case_id: str
    agent_name: str
    passed_accuracy: bool
    hallucination_detected: bool
    latency_ms: float = Field(ge=0.0)
    total_tokens: int = Field(default=0, ge=0)
    ai_credits: float = Field(default=0.0, ge=0.0)
    notes: list[str] = Field(default_factory=list)


class EvalSummary(BaseModel):
    """Aggregated evaluation report across a benchmark dataset."""

    dataset_name: str
    total_cases: int
    passed_cases: int
    accuracy_rate: float = Field(ge=0.0, le=1.0)
    hallucination_rate: float = Field(ge=0.0, le=1.0)
    avg_latency_ms: float = Field(ge=0.0)
    p95_latency_ms: float = Field(ge=0.0)
    total_tokens: int = Field(ge=0)
    total_ai_credits: float = Field(ge=0.0)
    outcomes: list[CaseOutcome]
