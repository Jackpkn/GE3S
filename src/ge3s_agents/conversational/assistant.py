"""Decoupled GE3S AI conversational router invoking task-specific agents."""

from __future__ import annotations

import json
import time
from typing import Any

from pydantic import BaseModel, Field

from ge3s_agents.conversational.schemas import ChatRequest, ChatResponse
from ge3s_agents.core.exceptions import AgentNotFoundError, ValidationFailedError
from ge3s_agents.core.security import scrub_pii
from ge3s_agents.llm.base import LLMProvider, TokenUsage
from ge3s_agents.llm.pricing import estimate_ai_credits, estimate_cost_usd
from ge3s_agents.orchestration.graph import AgentOrchestrator
from ge3s_agents.orchestration.registry import AgentRegistry

_ROUTER_SYSTEM_PROMPT = (
    "You are GE3S AI, the conversational sustainability assistant sitting above the GE3S Platform "
    "Suite's 10 task-specific AI agents. "
    "Given the user's message, conversation history, and available_agents (with their exact input "
    "schemas), decide whether to: "
    "(1) `invoke_agent`: when the user asks to perform an emissions calculation, EF lookup, GHG "
    "narrative, data validation/normalisation, ESG gap analysis, ESG score justification, climate "
    "scenario mapping, regulatory screening, supplier screening, or material substitution AND "
    "provides enough details to build a valid JSON payload matching the agent's input_schema "
    "(serialize the payload into `agent_payload_json`); "
    "(2) `clarify`: when the user wants a task agent but critical required fields are missing — "
    "ask a concise, helpful clarifying question in `direct_reply`; "
    "(3) `direct_answer`: for general questions about GE3S capabilities, available agents, or "
    "sustainability concepts — reply concisely in `direct_reply`."
)

_SYNTHESIS_SYSTEM_PROMPT = (
    "You are GE3S AI presenting the verified structured output of a task-specific GE3S agent "
    "back to the user. Write a clear, concise, well-formatted Markdown answer grounded strictly "
    "in `agent_output` and `warnings`. Highlight key numbers, decisions, flags, or next steps "
    "without inventing any figures or claims outside `agent_output`."
)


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


class GE3SAIConversationalLayer:
    """Conversational router decoupled from domain agents via AgentOrchestrator."""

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

    async def respond(self, request: ChatRequest, *, caller_id: str) -> ChatResponse:
        """Process a conversational turn and optionally dispatch a task-specific agent."""
        started = time.perf_counter()
        scrubbed_message, redactions = scrub_pii(request.message)
        scrubbed_history, hist_redactions = scrub_pii(
            [m.model_dump() for m in request.history[-10:]]
        )
        warnings: list[str] = []
        if (redactions + hist_redactions) > 0:
            warnings.append(
                f"Scrubbed {redactions + hist_redactions} PII item(s) before LLM processing."
            )

        catalog = self._compact_agent_catalog(request.preferred_agent)
        router_prompt = json.dumps(
            {
                "preferred_agent": request.preferred_agent,
                "history": scrubbed_history,
                "user_message": scrubbed_message,
                "available_agents": catalog,
            },
            indent=2,
        )
        router_res = await self._llm.generate_structured(
            system_prompt=_ROUTER_SYSTEM_PROMPT,
            user_prompt=router_prompt,
            response_model=_RouterDecision,
            tier="fast",
            max_tokens=1536,
            temperature=0.0,
        )
        decision = router_res.parsed
        router_usage = router_res.usage
        router_cost = estimate_cost_usd(
            router_res.model_id,
            router_usage,
            config_path=self._pricing_config_path,
        )
        router_credits = estimate_ai_credits(router_cost, config_path=self._pricing_config_path)

        valid_modes = ("invoke_agent", "clarify", "direct_answer")
        mode = decision.mode if decision.mode in valid_modes else "direct_answer"
        if mode != "invoke_agent" or not decision.agent_name:
            elapsed = round((time.perf_counter() - started) * 1000, 2)
            return ChatResponse(
                reply=decision.direct_reply or decision.reasoning,
                mode="clarify" if mode == "clarify" else "direct_answer",
                routing_reasoning=decision.reasoning,
                router_tokens=router_usage.total_tokens,
                total_tokens=router_usage.total_tokens,
                total_ai_credits=router_credits,
                total_latency_ms=elapsed,
                warnings=warnings,
            )

        payload_dict, parse_err = self._parse_payload_json(decision.agent_payload_json)
        if parse_err is not None:
            elapsed = round((time.perf_counter() - started) * 1000, 2)
            reply = (
                f"To run `{decision.agent_name}`, could you share structured details? ({parse_err})"
            )
            return ChatResponse(
                reply=reply,
                mode="clarify",
                routing_reasoning=decision.reasoning,
                router_tokens=router_usage.total_tokens,
                total_tokens=router_usage.total_tokens,
                total_ai_credits=router_credits,
                total_latency_ms=elapsed,
                warnings=warnings,
            )

        try:
            agent_run = await self._orchestrator.invoke(
                agent_name=decision.agent_name,
                payload=payload_dict,
                caller_id=f"ge3s_ai_conversational:{caller_id}",
            )
        except (AgentNotFoundError, ValidationFailedError) as exc:
            elapsed = round((time.perf_counter() - started) * 1000, 2)
            reply = (
                f"I need a bit more detail before running `{decision.agent_name}`: {exc.message}"
            )
            return ChatResponse(
                reply=reply,
                mode="clarify",
                routing_reasoning=decision.reasoning,
                router_tokens=router_usage.total_tokens,
                total_tokens=router_usage.total_tokens,
                total_ai_credits=router_credits,
                total_latency_ms=elapsed,
                warnings=[*warnings, exc.message],
            )

        synth_prompt = json.dumps(
            {
                "user_message": scrubbed_message,
                "invoked_agent": agent_run.agent_name,
                "tool_suite": agent_run.tool_suite,
                "agent_output": agent_run.output,
                "agent_warnings": agent_run.warnings,
            },
            indent=2,
        )
        synth_res = await self._llm.generate_structured(
            system_prompt=_SYNTHESIS_SYSTEM_PROMPT,
            user_prompt=synth_prompt,
            response_model=_SynthesizedReply,
            tier="fast",
            max_tokens=1024,
            temperature=0.0,
        )

        extra_usage: TokenUsage = router_usage + synth_res.usage
        synth_cost = estimate_cost_usd(
            synth_res.model_id,
            synth_res.usage,
            config_path=self._pricing_config_path,
        )
        synth_credits = estimate_ai_credits(synth_cost, config_path=self._pricing_config_path)

        total_tokens = extra_usage.total_tokens + agent_run.telemetry.usage.total_tokens
        total_credits = round(router_credits + synth_credits + agent_run.telemetry.ai_credits, 4)
        elapsed = round((time.perf_counter() - started) * 1000, 2)

        return ChatResponse(
            reply=synth_res.parsed.reply,
            mode="invoke_agent",
            routing_reasoning=decision.reasoning,
            invoked_agent=agent_run.agent_name,
            tool_suite=agent_run.tool_suite,
            agent_run=agent_run,
            router_tokens=extra_usage.total_tokens,
            total_tokens=total_tokens,
            total_ai_credits=total_credits,
            total_latency_ms=elapsed,
            warnings=[*warnings, *agent_run.warnings],
        )

    def _compact_agent_catalog(self, preferred: str | None) -> list[dict[str, Any]]:
        specs = self._registry.list_specs()
        if preferred:
            filtered = [s for s in specs if s.name == preferred]
            if filtered:
                specs = filtered
        return [
            {
                "name": s.name,
                "tool_suite": s.tool_suite,
                "description": s.description,
                "required_fields": s.input_schema.get("required", []),
                "input_properties": list(s.input_schema.get("properties", {}).keys()),
                "input_schema": s.input_schema if preferred else None,
            }
            for s in specs
        ]

    @staticmethod
    def _parse_payload_json(raw: str | None) -> tuple[dict[str, Any], str | None]:
        if not raw or not raw.strip():
            return {}, "Missing structured input payload."
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            return {}, f"Could not parse structured parameters ({exc.msg})."
        if not isinstance(parsed, dict):
            return {}, "Payload must be a JSON object."
        return parsed, None
