"""Internal structured LLM contracts for GE3S AI multi-agent routing and schema repair."""

from __future__ import annotations

from pydantic import BaseModel, Field


class _PlannedAgentCall(BaseModel):
    """Single task-specific agent invocation planned by the conversational router."""

    agent_name: str = Field(
        description="Exact canonical agent name from <available_agents>.",
    )
    agent_payload_json: str = Field(
        description="Valid JSON object string matching the chosen agent's input schema.",
    )
    purpose: str = Field(
        default="",
        max_length=200,
        description="Brief 5-12 word reason for invoking this agent.",
    )


class _RouterDecision(BaseModel):
    mode: str = Field(description="One of: invoke_agent, clarify, direct_answer")
    planned_calls: list[_PlannedAgentCall] = Field(
        default_factory=list,
        max_length=3,
        description="1 to 3 independent task-agent invocations when mode=invoke_agent.",
    )
    agent_name: str | None = Field(
        default=None,
        description="Backward-compatible single agent name if planned_calls is omitted.",
    )
    agent_payload_json: str | None = Field(
        default=None,
        description="Backward-compatible single JSON payload string if planned_calls is omitted.",
    )
    reasoning: str = Field(min_length=5, max_length=600)
    direct_reply: str | None = Field(
        default=None,
        description="Direct answer or clarifying question when not invoking an agent.",
    )

    def resolved_calls(self) -> list[_PlannedAgentCall]:
        """Return normalized bounded list of planned calls (1..3)."""
        if self.planned_calls:
            return self.planned_calls[:3]
        if self.agent_name:
            return [
                _PlannedAgentCall(
                    agent_name=self.agent_name,
                    agent_payload_json=self.agent_payload_json or "{}",
                    purpose=self.reasoning[:120],
                )
            ]
        return []


class _PayloadRepairResult(BaseModel):
    """Verifier-driven schema repair decision after a Pydantic validation failure."""

    can_repair: bool = Field(
        description="True only if all factual inputs exist and payload was structurally repaired.",
    )
    repaired_payload_json: str | None = Field(
        default=None,
        description="Strictly schema-compliant JSON object string when can_repair=true.",
    )
    clarifying_question: str | None = Field(
        default=None,
        max_length=500,
        description="Concise human-friendly question asking only for genuinely missing facts.",
    )


class _SynthesizedReply(BaseModel):
    reply: str = Field(min_length=5, max_length=5000)
