"""Decoupled GE3S AI conversational router invoking task-specific agents."""

from __future__ import annotations

import json
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any

from ge3s_agents.conversational.prompts import (
    DIRECT_ANSWER_STREAM_PROMPT,
    ROUTER_SYSTEM_PROMPT,
    STREAM_ROUTER_SYSTEM_PROMPT,
    SYNTHESIS_STREAM_PROMPT,
    SYNTHESIS_SYSTEM_PROMPT,
    _RouterDecision,
    _SynthesizedReply,
)
from ge3s_agents.conversational.schemas import ChatRequest, ChatResponse
from ge3s_agents.core.exceptions import (
    AgentNotFoundError,
    GE3SAgentError,
    ValidationFailedError,
)
from ge3s_agents.core.security import scrub_pii
from ge3s_agents.llm.base import LLMProvider, TokenUsage
from ge3s_agents.llm.pricing import estimate_ai_credits, estimate_cost_usd
from ge3s_agents.orchestration.graph import AgentOrchestrator
from ge3s_agents.orchestration.registry import AgentRegistry

_VALID_MODES = ("invoke_agent", "clarify", "direct_answer")


@dataclass(slots=True)
class _PreparedChat:
    scrubbed_message: str
    scrubbed_history: list[dict[str, Any]]
    catalog: list[dict[str, Any]]
    warnings: list[str]
    router_prompt: str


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
        """Process a conversational turn and return the complete response."""
        started = time.perf_counter()
        ctx = self._prepare_context(request)
        decision, router_usage, router_credits = await self._route(
            ctx.router_prompt, system_prompt=ROUTER_SYSTEM_PROMPT
        )

        mode = decision.mode if decision.mode in _VALID_MODES else "direct_answer"
        if mode != "invoke_agent" or not decision.agent_name:
            return self._build_non_agent_response(
                reply=decision.direct_reply or decision.reasoning,
                mode="clarify" if mode == "clarify" else "direct_answer",
                reasoning=decision.reasoning,
                router_tokens=router_usage.total_tokens,
                router_credits=router_credits,
                started=started,
                warnings=ctx.warnings,
            )

        payload_dict, parse_err = self._parse_payload_json(decision.agent_payload_json)
        if parse_err is not None:
            return self._build_non_agent_response(
                reply=(
                    f"To run `{decision.agent_name}`, could you share structured details? "
                    f"({parse_err})"
                ),
                mode="clarify",
                reasoning=decision.reasoning,
                router_tokens=router_usage.total_tokens,
                router_credits=router_credits,
                started=started,
                warnings=ctx.warnings,
            )

        try:
            agent_run = await self._orchestrator.invoke(
                agent_name=decision.agent_name,
                payload=payload_dict,
                caller_id=f"ge3s_ai_conversational:{caller_id}",
            )
        except (AgentNotFoundError, ValidationFailedError) as exc:
            return self._build_non_agent_response(
                reply=(
                    f"I need a bit more detail before running `{decision.agent_name}`: "
                    f"{exc.message}"
                ),
                mode="clarify",
                reasoning=decision.reasoning,
                router_tokens=router_usage.total_tokens,
                router_credits=router_credits,
                started=started,
                warnings=[*ctx.warnings, exc.message],
            )

        synth_prompt = self._build_synthesis_prompt(ctx.scrubbed_message, agent_run)
        synth_res = await self._llm.generate_structured(
            system_prompt=SYNTHESIS_SYSTEM_PROMPT,
            user_prompt=synth_prompt,
            response_model=_SynthesizedReply,
            tier="fast",
            max_tokens=1024,
            temperature=0.0,
        )

        extra_usage = router_usage + synth_res.usage
        synth_credits = self._credits_for_usage(synth_res.model_id, synth_res.usage)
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
            warnings=[*ctx.warnings, *agent_run.warnings],
        )

    async def respond_stream(
        self,
        request: ChatRequest,
        *,
        caller_id: str,
    ) -> AsyncIterator[dict[str, Any]]:
        """Stream live stage updates, structured agent outputs, and Markdown token deltas."""
        started = time.perf_counter()
        try:
            yield {
                "event": "status",
                "data": {"message": "Analysing request and selecting GE3S agent..."},
            }
            ctx = self._prepare_context(request)
            decision, router_usage, router_credits = await self._route(
                ctx.router_prompt, system_prompt=STREAM_ROUTER_SYSTEM_PROMPT
            )
            mode = decision.mode if decision.mode in _VALID_MODES else "direct_answer"

            if mode == "clarify":
                yield {
                    "event": "routing",
                    "data": {"mode": "clarify", "reasoning": decision.reasoning},
                }
                clarify_reply = decision.direct_reply or decision.reasoning
                yield {"event": "token", "data": {"delta": clarify_reply}}
                yield self._done_event(
                    mode="clarify",
                    reasoning=decision.reasoning,
                    router_tokens=router_usage.total_tokens,
                    total_tokens=router_usage.total_tokens,
                    total_ai_credits=router_credits,
                    started=started,
                    warnings=ctx.warnings,
                )
                return

            if mode != "invoke_agent" or not decision.agent_name:
                async for event in self._stream_direct_answer(
                    ctx=ctx,
                    decision=decision,
                    router_usage=router_usage,
                    router_credits=router_credits,
                    started=started,
                ):
                    yield event
                return

            async for event in self._stream_agent_invocation(
                ctx=ctx,
                decision=decision,
                caller_id=caller_id,
                router_usage=router_usage,
                router_credits=router_credits,
                started=started,
            ):
                yield event
        except GE3SAgentError as exc:
            yield {"event": "error", "data": {"code": exc.error_code, "message": exc.message}}
        except Exception as exc:
            yield {"event": "error", "data": {"code": "stream_error", "message": str(exc)}}

    async def _stream_direct_answer(
        self,
        *,
        ctx: _PreparedChat,
        decision: _RouterDecision,
        router_usage: TokenUsage,
        router_credits: float,
        started: float,
    ) -> AsyncIterator[dict[str, Any]]:
        yield {
            "event": "routing",
            "data": {"mode": "direct_answer", "reasoning": decision.reasoning},
        }
        yield {"event": "status", "data": {"message": "Drafting response..."}}
        direct_prompt = json.dumps(
            {
                "user_message": ctx.scrubbed_message,
                "history": ctx.scrubbed_history,
                "available_agents": ctx.catalog,
            },
            indent=2,
        )
        stream_usage, stream_credits, emitted = TokenUsage(), 0.0, False
        async for chunk in self._llm.stream_text(
            system_prompt=DIRECT_ANSWER_STREAM_PROMPT,
            user_prompt=direct_prompt,
            tier="fast",
            max_tokens=1024,
            temperature=0.0,
        ):
            if chunk.delta:
                emitted = True
                yield {"event": "token", "data": {"delta": chunk.delta}}
            if chunk.done and chunk.usage:
                stream_usage = chunk.usage
                model_id = chunk.model_id or self._llm.resolve_model("fast")
                stream_credits = self._credits_for_usage(model_id, chunk.usage)

        if not emitted:
            yield {"event": "token", "data": {"delta": decision.direct_reply or decision.reasoning}}

        combined_usage = router_usage + stream_usage
        yield self._done_event(
            mode="direct_answer",
            reasoning=decision.reasoning,
            router_tokens=combined_usage.total_tokens,
            total_tokens=combined_usage.total_tokens,
            total_ai_credits=round(router_credits + stream_credits, 4),
            started=started,
            warnings=ctx.warnings,
        )

    async def _stream_agent_invocation(
        self,
        *,
        ctx: _PreparedChat,
        decision: _RouterDecision,
        caller_id: str,
        router_usage: TokenUsage,
        router_credits: float,
        started: float,
    ) -> AsyncIterator[dict[str, Any]]:
        agent_name = decision.agent_name or ""
        yield {
            "event": "routing",
            "data": {
                "mode": "invoke_agent",
                "agent_name": agent_name,
                "reasoning": decision.reasoning,
            },
        }
        payload_dict, parse_err = self._parse_payload_json(decision.agent_payload_json)
        if parse_err is not None:
            clarify_msg = (
                f"To run `{agent_name}`, could you share structured details? ({parse_err})"
            )
            yield {"event": "token", "data": {"delta": clarify_msg}}
            yield self._done_event(
                mode="clarify",
                reasoning=decision.reasoning,
                router_tokens=router_usage.total_tokens,
                total_tokens=router_usage.total_tokens,
                total_ai_credits=router_credits,
                started=started,
                warnings=ctx.warnings,
            )
            return

        yield {"event": "status", "data": {"message": f"Running {agent_name}..."}}
        try:
            agent_run = await self._orchestrator.invoke(
                agent_name=agent_name,
                payload=payload_dict,
                caller_id=f"ge3s_ai_conversational:{caller_id}",
            )
        except (AgentNotFoundError, ValidationFailedError) as exc:
            clarify_msg = f"I need a bit more detail before running `{agent_name}`: {exc.message}"
            yield {"event": "token", "data": {"delta": clarify_msg}}
            yield self._done_event(
                mode="clarify",
                reasoning=decision.reasoning,
                router_tokens=router_usage.total_tokens,
                total_tokens=router_usage.total_tokens,
                total_ai_credits=router_credits,
                started=started,
                warnings=[*ctx.warnings, exc.message],
            )
            return

        combined_warnings = [*ctx.warnings, *agent_run.warnings]
        yield {
            "event": "agent_result",
            "data": {
                "invoked_agent": agent_run.agent_name,
                "tool_suite": agent_run.tool_suite,
                "agent_run": agent_run.model_dump(mode="json"),
                "warnings": combined_warnings,
            },
        }
        yield {"event": "status", "data": {"message": "Streaming verified summary..."}}

        synth_prompt = self._build_synthesis_prompt(ctx.scrubbed_message, agent_run)
        synth_usage, synth_credits = TokenUsage(), 0.0
        async for chunk in self._llm.stream_text(
            system_prompt=SYNTHESIS_STREAM_PROMPT,
            user_prompt=synth_prompt,
            tier="fast",
            max_tokens=1024,
            temperature=0.0,
        ):
            if chunk.delta:
                yield {"event": "token", "data": {"delta": chunk.delta}}
            if chunk.done and chunk.usage:
                synth_usage = chunk.usage
                model_id = chunk.model_id or self._llm.resolve_model("fast")
                synth_credits = self._credits_for_usage(model_id, chunk.usage)

        extra_usage = router_usage + synth_usage
        total_tokens = extra_usage.total_tokens + agent_run.telemetry.usage.total_tokens
        total_credits = round(
            router_credits + synth_credits + agent_run.telemetry.ai_credits, 4
        )
        yield self._done_event(
            mode="invoke_agent",
            reasoning=decision.reasoning,
            invoked_agent=agent_run.agent_name,
            tool_suite=agent_run.tool_suite,
            router_tokens=extra_usage.total_tokens,
            total_tokens=total_tokens,
            total_ai_credits=total_credits,
            started=started,
            warnings=combined_warnings,
        )

    def _prepare_context(self, request: ChatRequest) -> _PreparedChat:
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
        return _PreparedChat(
            scrubbed_message=scrubbed_message,
            scrubbed_history=scrubbed_history,
            catalog=catalog,
            warnings=warnings,
            router_prompt=router_prompt,
        )

    async def _route(
        self, router_prompt: str, *, system_prompt: str
    ) -> tuple[_RouterDecision, TokenUsage, float]:
        router_res = await self._llm.generate_structured(
            system_prompt=system_prompt,
            user_prompt=router_prompt,
            response_model=_RouterDecision,
            tier="fast",
            max_tokens=1536,
            temperature=0.0,
        )
        credits = self._credits_for_usage(router_res.model_id, router_res.usage)
        return router_res.parsed, router_res.usage, credits

    def _credits_for_usage(self, model_id: str, usage: TokenUsage) -> float:
        cost = estimate_cost_usd(model_id, usage, config_path=self._pricing_config_path)
        return estimate_ai_credits(cost, config_path=self._pricing_config_path)

    @staticmethod
    def _build_synthesis_prompt(scrubbed_message: str, agent_run: Any) -> str:
        return json.dumps(
            {
                "user_message": scrubbed_message,
                "invoked_agent": agent_run.agent_name,
                "tool_suite": agent_run.tool_suite,
                "agent_output": agent_run.output,
                "agent_warnings": agent_run.warnings,
            },
            indent=2,
        )

    @staticmethod
    def _build_non_agent_response(
        *,
        reply: str,
        mode: str,
        reasoning: str,
        router_tokens: int,
        router_credits: float,
        started: float,
        warnings: list[str],
    ) -> ChatResponse:
        elapsed = round((time.perf_counter() - started) * 1000, 2)
        return ChatResponse(
            reply=reply,
            mode="clarify" if mode == "clarify" else "direct_answer",
            routing_reasoning=reasoning,
            router_tokens=router_tokens,
            total_tokens=router_tokens,
            total_ai_credits=router_credits,
            total_latency_ms=elapsed,
            warnings=warnings,
        )

    @staticmethod
    def _done_event(
        *,
        mode: str,
        reasoning: str,
        router_tokens: int,
        total_tokens: int,
        total_ai_credits: float,
        started: float,
        warnings: list[str],
        invoked_agent: str | None = None,
        tool_suite: str | None = None,
    ) -> dict[str, Any]:
        elapsed = round((time.perf_counter() - started) * 1000, 2)
        return {
            "event": "done",
            "data": {
                "mode": mode,
                "routing_reasoning": reasoning,
                "invoked_agent": invoked_agent,
                "tool_suite": tool_suite,
                "router_tokens": router_tokens,
                "total_tokens": total_tokens,
                "total_ai_credits": total_ai_credits,
                "total_latency_ms": elapsed,
                "warnings": warnings,
            },
        }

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
