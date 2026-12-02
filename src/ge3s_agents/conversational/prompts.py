"""Internal structured LLM contracts for GE3S AI conversational routing."""

from __future__ import annotations

from pydantic import BaseModel, Field


class _RouterDecision(BaseModel):
    mode: str = Field(description="One of: invoke_agent, clarify, direct_answer")
    agent_name: str | None = Field(
        default=None,
        description="Exact canonical agent name from available_agents when mode=invoke_agent.",
    )
    agent_payload_json: str | None = Field(
        default=None,
        description="Valid JSON string matching the chosen agent's input_schema.",
    )
    reasoning: str = Field(min_length=5, max_length=600)
    direct_reply: str | None = Field(
        default=None,
        description="Direct answer or clarifying question when not invoking an agent.",
    )


class _SynthesizedReply(BaseModel):
    reply: str = Field(min_length=5, max_length=4000)
