"""Reusable BaseAgent contract shared by all GE3S domain agents."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError

from ge3s_agents.core.exceptions import ValidationFailedError
from ge3s_agents.llm.base import LLMProvider, TokenUsage

PriorityLevel = Literal["High", "Medium", "Low"]


class AgentSpec(BaseModel):
    """Discoverable agent metadata exposed to the GE3S AI conversational layer."""

    name: str
    tool_suite: str
    description: str
    priority: PriorityLevel
    phase: str
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]


class AgentExecutionResult(BaseModel):
    """Normalized execution payload returned by every domain agent."""

    output: dict[str, Any]
    usage: TokenUsage = Field(default_factory=TokenUsage)
    model_id: str = "deterministic"
    provider: str = "deterministic"
    llm_calls: int = Field(default=0, ge=0)
    warnings: list[str] = Field(default_factory=list)


class BaseAgent[TIn: BaseModel, TOut: BaseModel](ABC):
    """Abstract base class enforcing strict I/O contracts across all 10 GE3S agents."""

    name: str
    tool_suite: str
    description: str
    priority: PriorityLevel = "High"
    phase: str = "Month 1-2"
    input_model: type[TIn]
    output_model: type[TOut]

    def validate_input(self, raw_payload: dict[str, Any]) -> TIn:
        """Validate raw JSON payload against the agent's Pydantic input schema."""
        try:
            return self.input_model.model_validate(raw_payload)
        except ValidationError as exc:
            raise ValidationFailedError(
                f"Invalid input for agent '{self.name}'.",
                details={"errors": exc.errors(include_url=False)},
            ) from exc

    def spec(self) -> AgentSpec:
        """Export machine-readable metadata and JSON schemas for agent discovery."""
        return AgentSpec(
            name=self.name,
            tool_suite=self.tool_suite,
            description=self.description,
            priority=self.priority,
            phase=self.phase,
            input_schema=self.input_model.model_json_schema(),
            output_schema=self.output_model.model_json_schema(),
        )

    @abstractmethod
    async def execute(self, payload: TIn, llm: LLMProvider) -> AgentExecutionResult:
        """Execute deterministic checks and LLM reasoning for this agent."""
