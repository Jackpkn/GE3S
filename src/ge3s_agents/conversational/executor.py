"""Bounded agent call executor with lazy JSON Schema loading and 1-shot verifier repair."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from ge3s_agents.conversational.prompts import _PayloadRepairResult, _PlannedAgentCall
from ge3s_agents.core.exceptions import AgentNotFoundError, ValidationFailedError
from ge3s_agents.core.logging import get_logger
from ge3s_agents.llm.base import LLMProvider, TokenUsage
from ge3s_agents.llm.pricing import estimate_ai_credits, estimate_cost_usd
from ge3s_agents.orchestration.graph import AgentOrchestrator
from ge3s_agents.orchestration.registry import AgentRegistry
from ge3s_agents.orchestration.state import RunEnvelope
from ge3s_agents.prompts import CONVERSATIONAL_PAYLOAD_REPAIR_PROMPT

logger = get_logger(__name__)


@dataclass(slots=True)
class PlannedCallOutcome:
    """Outcome of running a single planned agent call with optional 1-shot schema repair."""

    agent_name: str
    agent_run: RunEnvelope | None = None
    repaired: bool = False
    clarifying_question: str | None = None
    warning: str | None = None
    repair_usage: TokenUsage = field(default_factory=TokenUsage)
    repair_credits: float = 0.0


def parse_payload_json(raw: str | None) -> tuple[dict[str, Any], str | None]:
    """Parse a JSON object payload string or return a concise validation error."""
    if not raw or not raw.strip():
        return {}, "Missing structured input payload."
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        return {}, f"Invalid JSON payload ({exc.msg})."
    if not isinstance(parsed, dict):
        return {}, "Payload must be a JSON object."
    return parsed, None


class PlannedCallExecutor:
    """Executes domain agent calls with bounded verifier-driven payload repair (max 1 retry)."""

    def __init__(
        self,
        *,
        registry: AgentRegistry,
        orchestrator: AgentOrchestrator,
        llm: LLMProvider,
        pricing_config_path: str | None = None,
    ) -> None:
        self._registry = registry
        self._orchestrator = orchestrator
        self._llm = llm
        self._pricing_config_path = pricing_config_path

    async def execute_one(
        self,
        call: _PlannedAgentCall,
        *,
        caller_id: str,
        user_message: str,
        org_memory: list[dict[str, Any]] | None,
        thread_summary: dict[str, Any] | None,
        history: list[dict[str, Any]],
    ) -> PlannedCallOutcome:
        """Invoke an agent; on schema failure lazily load exact input_schema and repair once."""
        try:
            agent = self._registry.get(call.agent_name)
        except AgentNotFoundError as exc:
            return PlannedCallOutcome(
                agent_name=call.agent_name,
                clarifying_question=f"Agent `{call.agent_name}` is not available ({exc.message}).",
                warning=exc.message,
            )

        payload_dict, parse_err = parse_payload_json(call.agent_payload_json)
        validation_err: dict[str, Any] | None = None
        if parse_err is None:
            try:
                run = await self._orchestrator.invoke(
                    agent_name=call.agent_name,
                    payload=payload_dict,
                    caller_id=f"ge3s_ai_conversational:{caller_id}",
                )
                return PlannedCallOutcome(agent_name=call.agent_name, agent_run=run)
            except ValidationFailedError as exc:
                validation_err = {"message": exc.message, "details": exc.details}
        else:
            validation_err = {"message": parse_err, "details": {}}

        return await self._attempt_bounded_repair(
            call=call,
            target_schema=agent.spec().input_schema,
            validation_error=validation_err,
            caller_id=caller_id,
            user_message=user_message,
            org_memory=org_memory,
            thread_summary=thread_summary,
            history=history,
        )

    async def _attempt_bounded_repair(
        self,
        *,
        call: _PlannedAgentCall,
        target_schema: dict[str, Any],
        validation_error: dict[str, Any],
        caller_id: str,
        user_message: str,
        org_memory: list[dict[str, Any]] | None,
        thread_summary: dict[str, Any] | None,
        history: list[dict[str, Any]],
    ) -> PlannedCallOutcome:
        built = CONVERSATIONAL_PAYLOAD_REPAIR_PROMPT.build(
            dynamic_sections={
                "agent_name": call.agent_name,
                "failed_payload": call.agent_payload_json,
                "validation_error": validation_error,
                "target_input_schema": target_schema,
                "org_memory": org_memory,
                "thread_summary": thread_summary,
                "conversation_history": history,
                "user_input": user_message,
            }
        )
        try:
            repair_res = await self._llm.generate_structured(
                system_prompt=built.system_prompt,
                user_prompt=built.user_prompt,
                response_model=_PayloadRepairResult,
                tier="fast",
                max_tokens=1536,
                temperature=0.0,
                enable_cache=False,
            )
        except Exception as exc:
            logger.warning("payload_repair_failed", agent=call.agent_name, reason=str(exc))
            return PlannedCallOutcome(
                agent_name=call.agent_name,
                clarifying_question=(
                    f"To run `{call.agent_name}`, could you share a few more structured details? "
                    f"({validation_error['message']})"
                ),
                warning=str(validation_error["message"]),
            )

        repair_cost = estimate_cost_usd(
            repair_res.model_id,
            repair_res.usage,
            config_path=self._pricing_config_path,
        )
        repair_credits = estimate_ai_credits(
            repair_cost, config_path=self._pricing_config_path
        )
        parsed = repair_res.parsed

        if not parsed.can_repair or not parsed.repaired_payload_json:
            question = parsed.clarifying_question or (
                f"To run `{call.agent_name}`, could you provide the missing required details?"
            )
            return PlannedCallOutcome(
                agent_name=call.agent_name,
                clarifying_question=question,
                warning=str(validation_error["message"]),
                repair_usage=repair_res.usage,
                repair_credits=repair_credits,
            )

        repaired_dict, repair_parse_err = parse_payload_json(parsed.repaired_payload_json)
        if repair_parse_err is not None:
            return PlannedCallOutcome(
                agent_name=call.agent_name,
                clarifying_question=parsed.clarifying_question
                or f"Could you clarify the inputs needed for `{call.agent_name}`?",
                warning=repair_parse_err,
                repair_usage=repair_res.usage,
                repair_credits=repair_credits,
            )

        try:
            run = await self._orchestrator.invoke(
                agent_name=call.agent_name,
                payload=repaired_dict,
                caller_id=f"ge3s_ai_conversational:{caller_id}",
            )
            logger.info("payload_repair_succeeded", agent=call.agent_name)
            return PlannedCallOutcome(
                agent_name=call.agent_name,
                agent_run=run,
                repaired=True,
                repair_usage=repair_res.usage,
                repair_credits=repair_credits,
            )
        except ValidationFailedError as exc:
            question = parsed.clarifying_question or (
                f"I need a bit more detail before running `{call.agent_name}`: {exc.message}"
            )
            return PlannedCallOutcome(
                agent_name=call.agent_name,
                clarifying_question=question,
                warning=exc.message,
                repair_usage=repair_res.usage,
                repair_credits=repair_credits,
            )
