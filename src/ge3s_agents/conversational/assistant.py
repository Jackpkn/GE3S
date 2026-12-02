"""Decoupled GE3S AI conversational router with prompt caching, threads, and memory."""

from __future__ import annotations

import asyncio
import json
import time
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any

from ge3s_agents.conversational.prompts import _RouterDecision, _SynthesizedReply
from ge3s_agents.conversational.schemas import ChatRequest, ChatResponse
from ge3s_agents.core.exceptions import (
    AgentNotFoundError,
    GE3SAgentError,
    ValidationFailedError,
)
from ge3s_agents.core.security import scrub_pii
from ge3s_agents.llm.base import LLMProvider, TokenUsage
from ge3s_agents.llm.pricing import estimate_ai_credits, estimate_cost_usd
from ge3s_agents.memory.extractor import MemoryExtractor
from ge3s_agents.memory.schemas import ChatThreadSummary, MemoryRecord, ThreadMessageRecord
from ge3s_agents.memory.store import MemoryStore
from ge3s_agents.orchestration.graph import AgentOrchestrator
from ge3s_agents.orchestration.registry import AgentRegistry
from ge3s_agents.prompts import (
    CONVERSATIONAL_DIRECT_ANSWER_PROMPT,
    CONVERSATIONAL_ROUTER_PROMPT,
    CONVERSATIONAL_STREAM_ROUTER_PROMPT,
    CONVERSATIONAL_SYNTHESIS_PROMPT,
    CONVERSATIONAL_SYNTHESIS_STREAM_PROMPT,
    PromptTemplate,
    render_cacheable_block,
)

_VALID_MODES = ("invoke_agent", "clarify", "direct_answer")
_BACKGROUND_TASKS: set[asyncio.Task[Any]] = set()


async def flush_background_memory_tasks() -> None:
    """Await any in-flight background memory extraction tasks (useful in tests/shutdown)."""
    if _BACKGROUND_TASKS:
        await asyncio.gather(*list(_BACKGROUND_TASKS), return_exceptions=True)


@dataclass(slots=True)
class _PreparedChat:
    thread_id: str | None
    thread_summary: ChatThreadSummary | None
    scrubbed_message: str
    scrubbed_history: list[dict[str, Any]]
    cacheable_catalog_block: str
    memories: list[MemoryRecord]
    warnings: list[str]
    preferred_agent: str | None
    use_memory: bool


class GE3SAIConversationalLayer:
    """Conversational router with prefix-stable prompt caching and two-tier memory."""

    def __init__(
        self,
        *,
        registry: AgentRegistry,
        orchestrator: AgentOrchestrator,
        llm: LLMProvider,
        pricing_config_path: str | None = None,
        memory_store: MemoryStore | None = None,
        enable_memory_extraction: bool = True,
    ) -> None:
        self._registry = registry
        self._orchestrator = orchestrator
        self._llm = llm
        self._pricing_config_path = pricing_config_path
        self._memory_store = memory_store
        self._enable_memory_extraction = enable_memory_extraction and memory_store is not None
        self._extractor = (
            MemoryExtractor(llm=llm, memory_store=memory_store)
            if self._enable_memory_extraction and memory_store is not None
            else None
        )

    async def respond(self, request: ChatRequest, *, caller_id: str) -> ChatResponse:
        """Process a conversational turn and return the complete response."""
        started = time.perf_counter()
        ctx = await self._prepare_context(request, caller_id=caller_id)
        decision, router_usage, router_credits, prompt_ver = await self._route(
            ctx, template=CONVERSATIONAL_ROUTER_PROMPT
        )

        mode = decision.mode if decision.mode in _VALID_MODES else "direct_answer"
        if mode != "invoke_agent" or not decision.agent_name:
            reply = decision.direct_reply or decision.reasoning
            resolved_mode = "clarify" if mode == "clarify" else "direct_answer"
            response = self._build_non_agent_response(
                ctx=ctx,
                reply=reply,
                mode=resolved_mode,
                reasoning=decision.reasoning,
                usage=router_usage,
                credits=router_credits,
                prompt_version=prompt_ver,
                started=started,
                warnings=ctx.warnings,
            )
            await self._persist_assistant_and_extract(
                ctx=ctx, caller_id=caller_id, reply=reply, mode=resolved_mode, response=response
            )
            return response

        payload_dict, parse_err = self._parse_payload_json(decision.agent_payload_json)
        if parse_err is not None:
            reply = (
                f"To run `{decision.agent_name}`, could you share structured details? ({parse_err})"
            )
            response = self._build_non_agent_response(
                ctx=ctx,
                reply=reply,
                mode="clarify",
                reasoning=decision.reasoning,
                usage=router_usage,
                credits=router_credits,
                prompt_version=prompt_ver,
                started=started,
                warnings=ctx.warnings,
            )
            await self._persist_assistant_and_extract(
                ctx=ctx, caller_id=caller_id, reply=reply, mode="clarify", response=response
            )
            return response

        try:
            agent_run = await self._orchestrator.invoke(
                agent_name=decision.agent_name,
                payload=payload_dict,
                caller_id=f"ge3s_ai_conversational:{caller_id}",
            )
        except (AgentNotFoundError, ValidationFailedError) as exc:
            reply = (
                f"I need a bit more detail before running `{decision.agent_name}`: {exc.message}"
            )
            response = self._build_non_agent_response(
                ctx=ctx,
                reply=reply,
                mode="clarify",
                reasoning=decision.reasoning,
                usage=router_usage,
                credits=router_credits,
                prompt_version=prompt_ver,
                started=started,
                warnings=[*ctx.warnings, exc.message],
            )
            await self._persist_assistant_and_extract(
                ctx=ctx, caller_id=caller_id, reply=reply, mode="clarify", response=response
            )
            return response

        synth_built = CONVERSATIONAL_SYNTHESIS_PROMPT.build(
            dynamic_sections=self._synthesis_sections(ctx, agent_run)
        )
        synth_res = await self._llm.generate_structured(
            system_prompt=synth_built.system_prompt,
            user_prompt=synth_built.user_prompt,
            response_model=_SynthesizedReply,
            tier="fast",
            max_tokens=1024,
            temperature=0.0,
            enable_cache=synth_built.enable_cache,
        )

        extra_usage = router_usage + synth_res.usage
        total_usage = extra_usage + agent_run.telemetry.usage
        synth_credits = self._credits_for_usage(synth_res.model_id, synth_res.usage)
        total_credits = round(router_credits + synth_credits + agent_run.telemetry.ai_credits, 4)
        elapsed = round((time.perf_counter() - started) * 1000, 2)

        response = ChatResponse(
            reply=synth_res.parsed.reply,
            mode="invoke_agent",
            routing_reasoning=decision.reasoning,
            thread_id=ctx.thread_id,
            invoked_agent=agent_run.agent_name,
            tool_suite=agent_run.tool_suite,
            agent_run=agent_run,
            router_tokens=extra_usage.total_tokens,
            total_tokens=total_usage.total_tokens,
            cache_read_tokens=total_usage.cache_read_tokens,
            cache_write_tokens=total_usage.cache_write_tokens,
            total_ai_credits=total_credits,
            total_latency_ms=elapsed,
            memories_used=len(ctx.memories),
            prompt_version=prompt_ver,
            warnings=[*ctx.warnings, *agent_run.warnings],
        )
        await self._persist_assistant_and_extract(
            ctx=ctx,
            caller_id=caller_id,
            reply=response.reply,
            mode="invoke_agent",
            response=response,
            agent_run_dict=agent_run.model_dump(mode="json"),
        )
        return response

    async def respond_stream(
        self,
        request: ChatRequest,
        *,
        caller_id: str,
    ) -> AsyncIterator[dict[str, Any]]:
        """Stream live stage updates, thread/memory metadata, agent output, and tokens."""
        started = time.perf_counter()
        try:
            yield {
                "event": "status",
                "data": {"message": "Analysing request and selecting GE3S agent..."},
            }
            ctx = await self._prepare_context(request, caller_id=caller_id)
            if ctx.thread_id:
                yield {
                    "event": "thread",
                    "data": {
                        "thread_id": ctx.thread_id,
                        "title": ctx.thread_summary.title if ctx.thread_summary else "New chat",
                        "memories_used": len(ctx.memories),
                    },
                }

            decision, router_usage, router_credits, prompt_ver = await self._route(
                ctx, template=CONVERSATIONAL_STREAM_ROUTER_PROMPT
            )
            mode = decision.mode if decision.mode in _VALID_MODES else "direct_answer"

            if mode == "clarify":
                clarify_reply = decision.direct_reply or decision.reasoning
                yield {
                    "event": "routing",
                    "data": {"mode": "clarify", "reasoning": decision.reasoning},
                }
                yield {"event": "token", "data": {"delta": clarify_reply}}
                done_evt = self._done_event(
                    ctx=ctx,
                    mode="clarify",
                    reasoning=decision.reasoning,
                    router_tokens=router_usage.total_tokens,
                    total_usage=router_usage,
                    total_ai_credits=router_credits,
                    prompt_version=prompt_ver,
                    started=started,
                    warnings=ctx.warnings,
                )
                await self._persist_streamed_turn(
                    ctx=ctx,
                    caller_id=caller_id,
                    reply=clarify_reply,
                    done_data=done_evt["data"],
                )
                yield done_evt
                return

            if mode != "invoke_agent" or not decision.agent_name:
                async for event in self._stream_direct_answer(
                    ctx=ctx,
                    caller_id=caller_id,
                    decision=decision,
                    router_usage=router_usage,
                    router_credits=router_credits,
                    prompt_version=prompt_ver,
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
                prompt_version=prompt_ver,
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
        caller_id: str,
        decision: _RouterDecision,
        router_usage: TokenUsage,
        router_credits: float,
        prompt_version: str,
        started: float,
    ) -> AsyncIterator[dict[str, Any]]:
        yield {
            "event": "routing",
            "data": {"mode": "direct_answer", "reasoning": decision.reasoning},
        }
        yield {"event": "status", "data": {"message": "Drafting response..."}}

        built = CONVERSATIONAL_DIRECT_ANSWER_PROMPT.build(
            cacheable_context=ctx.cacheable_catalog_block,
            dynamic_sections={
                "org_memory": self._format_memories(ctx.memories),
                "conversation_history": ctx.scrubbed_history,
                "user_input": ctx.scrubbed_message,
            },
        )
        stream_usage, stream_credits = TokenUsage(), 0.0
        parts: list[str] = []
        async for chunk in self._llm.stream_text(
            system_prompt=built.system_prompt,
            user_prompt=built.user_prompt,
            cacheable_context=built.cacheable_context,
            enable_cache=built.enable_cache,
            tier="fast",
            max_tokens=1024,
            temperature=0.0,
        ):
            if chunk.delta:
                parts.append(chunk.delta)
                yield {"event": "token", "data": {"delta": chunk.delta}}
            if chunk.done and chunk.usage:
                stream_usage = chunk.usage
                model_id = chunk.model_id or self._llm.resolve_model("fast")
                stream_credits = self._credits_for_usage(model_id, chunk.usage)

        if not parts:
            fallback = decision.direct_reply or decision.reasoning
            parts.append(fallback)
            yield {"event": "token", "data": {"delta": fallback}}

        combined_usage = router_usage + stream_usage
        done_evt = self._done_event(
            ctx=ctx,
            mode="direct_answer",
            reasoning=decision.reasoning,
            router_tokens=combined_usage.total_tokens,
            total_usage=combined_usage,
            total_ai_credits=round(router_credits + stream_credits, 4),
            prompt_version=prompt_version,
            started=started,
            warnings=ctx.warnings,
        )
        await self._persist_streamed_turn(
            ctx=ctx,
            caller_id=caller_id,
            reply="".join(parts),
            done_data=done_evt["data"],
        )
        yield done_evt

    async def _stream_agent_invocation(
        self,
        *,
        ctx: _PreparedChat,
        decision: _RouterDecision,
        caller_id: str,
        router_usage: TokenUsage,
        router_credits: float,
        prompt_version: str,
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
            done_evt = self._done_event(
                ctx=ctx,
                mode="clarify",
                reasoning=decision.reasoning,
                router_tokens=router_usage.total_tokens,
                total_usage=router_usage,
                total_ai_credits=router_credits,
                prompt_version=prompt_version,
                started=started,
                warnings=ctx.warnings,
            )
            await self._persist_streamed_turn(
                ctx=ctx, caller_id=caller_id, reply=clarify_msg, done_data=done_evt["data"]
            )
            yield done_evt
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
            done_evt = self._done_event(
                ctx=ctx,
                mode="clarify",
                reasoning=decision.reasoning,
                router_tokens=router_usage.total_tokens,
                total_usage=router_usage,
                total_ai_credits=router_credits,
                prompt_version=prompt_version,
                started=started,
                warnings=[*ctx.warnings, exc.message],
            )
            await self._persist_streamed_turn(
                ctx=ctx, caller_id=caller_id, reply=clarify_msg, done_data=done_evt["data"]
            )
            yield done_evt
            return

        combined_warnings = [*ctx.warnings, *agent_run.warnings]
        agent_run_json = agent_run.model_dump(mode="json")
        yield {
            "event": "agent_result",
            "data": {
                "invoked_agent": agent_run.agent_name,
                "tool_suite": agent_run.tool_suite,
                "agent_run": agent_run_json,
                "warnings": combined_warnings,
            },
        }
        yield {"event": "status", "data": {"message": "Streaming verified summary..."}}

        synth_built = CONVERSATIONAL_SYNTHESIS_STREAM_PROMPT.build(
            dynamic_sections=self._synthesis_sections(ctx, agent_run)
        )
        synth_usage, synth_credits = TokenUsage(), 0.0
        parts: list[str] = []
        async for chunk in self._llm.stream_text(
            system_prompt=synth_built.system_prompt,
            user_prompt=synth_built.user_prompt,
            enable_cache=synth_built.enable_cache,
            tier="fast",
            max_tokens=1024,
            temperature=0.0,
        ):
            if chunk.delta:
                parts.append(chunk.delta)
                yield {"event": "token", "data": {"delta": chunk.delta}}
            if chunk.done and chunk.usage:
                synth_usage = chunk.usage
                model_id = chunk.model_id or self._llm.resolve_model("fast")
                synth_credits = self._credits_for_usage(model_id, chunk.usage)

        extra_usage = router_usage + synth_usage
        total_usage = extra_usage + agent_run.telemetry.usage
        total_credits = round(
            router_credits + synth_credits + agent_run.telemetry.ai_credits, 4
        )
        done_evt = self._done_event(
            ctx=ctx,
            mode="invoke_agent",
            reasoning=decision.reasoning,
            invoked_agent=agent_run.agent_name,
            tool_suite=agent_run.tool_suite,
            router_tokens=extra_usage.total_tokens,
            total_usage=total_usage,
            total_ai_credits=total_credits,
            prompt_version=prompt_version,
            started=started,
            warnings=combined_warnings,
        )
        await self._persist_streamed_turn(
            ctx=ctx,
            caller_id=caller_id,
            reply="".join(parts),
            done_data=done_evt["data"],
            agent_run_dict=agent_run_json,
        )
        yield done_evt

    async def _prepare_context(
        self, request: ChatRequest, *, caller_id: str
    ) -> _PreparedChat:
        scrubbed_message, redactions = scrub_pii(request.message)
        raw_history = [m.model_dump() for m in request.history[-10:]]
        thread_id = request.thread_id
        thread_summary: ChatThreadSummary | None = None
        memories: list[MemoryRecord] = []

        if self._memory_store is not None:
            if thread_id and not raw_history:
                existing_thread = await self._memory_store.get_thread(
                    namespace=caller_id, thread_id=thread_id
                )
                if existing_thread is not None:
                    raw_history = [
                        {"role": m.role, "content": m.content}
                        for m in existing_thread.messages[-10:]
                    ]
            thread_id = thread_id or str(uuid.uuid4())
            if request.use_memory:
                memories = await self._memory_store.retrieve_relevant_memories(
                    namespace=caller_id, query=scrubbed_message, limit=8
                )
            thread_summary = await self._memory_store.append_message(
                namespace=caller_id,
                message=ThreadMessageRecord(
                    message_id=str(uuid.uuid4()),
                    thread_id=thread_id,
                    role="user",
                    content=scrubbed_message,
                ),
            )

        scrubbed_history, hist_redactions = scrub_pii(raw_history)
        warnings: list[str] = []
        if (redactions + hist_redactions) > 0:
            warnings.append(
                f"Scrubbed {redactions + hist_redactions} PII item(s) before LLM processing."
            )
        catalog = self._compact_agent_catalog(request.preferred_agent)
        cacheable_catalog_block = render_cacheable_block("available_agents", catalog)
        return _PreparedChat(
            thread_id=thread_id,
            thread_summary=thread_summary,
            scrubbed_message=scrubbed_message,
            scrubbed_history=scrubbed_history,
            cacheable_catalog_block=cacheable_catalog_block,
            memories=memories,
            warnings=warnings,
            preferred_agent=request.preferred_agent,
            use_memory=request.use_memory,
        )

    async def _route(
        self, ctx: _PreparedChat, *, template: PromptTemplate
    ) -> tuple[_RouterDecision, TokenUsage, float, str]:
        built = template.build(
            cacheable_context=ctx.cacheable_catalog_block,
            dynamic_sections={
                "org_memory": self._format_memories(ctx.memories),
                "preferred_agent": ctx.preferred_agent,
                "conversation_history": ctx.scrubbed_history,
                "user_input": ctx.scrubbed_message,
            },
        )
        router_res = await self._llm.generate_structured(
            system_prompt=built.system_prompt,
            user_prompt=built.user_prompt,
            cacheable_context=built.cacheable_context,
            enable_cache=built.enable_cache,
            response_model=_RouterDecision,
            tier="fast",
            max_tokens=1536,
            temperature=0.0,
        )
        credits = self._credits_for_usage(router_res.model_id, router_res.usage)
        version_tag = f"{built.prompt_id}@{built.version}:{built.prefix_hash}"
        return router_res.parsed, router_res.usage, credits, version_tag

    async def _persist_assistant_and_extract(
        self,
        *,
        ctx: _PreparedChat,
        caller_id: str,
        reply: str,
        mode: str,
        response: ChatResponse,
        agent_run_dict: dict[str, Any] | None = None,
    ) -> None:
        if self._memory_store is None or not ctx.thread_id:
            return
        await self._memory_store.append_message(
            namespace=caller_id,
            message=ThreadMessageRecord(
                message_id=str(uuid.uuid4()),
                thread_id=ctx.thread_id,
                role="assistant",
                content=reply,
                mode="invoke_agent"
                if mode == "invoke_agent"
                else ("clarify" if mode == "clarify" else "direct_answer"),
                routing_reasoning=response.routing_reasoning,
                invoked_agent=response.invoked_agent,
                tool_suite=response.tool_suite,
                agent_run=agent_run_dict,
                total_tokens=response.total_tokens,
                cache_read_tokens=response.cache_read_tokens,
                total_ai_credits=response.total_ai_credits,
                total_latency_ms=response.total_latency_ms,
                warnings=response.warnings,
            ),
        )
        self._schedule_memory_extraction(
            ctx=ctx,
            caller_id=caller_id,
            reply=reply,
            invoked_agent=response.invoked_agent,
            agent_output=agent_run_dict.get("output") if agent_run_dict else None,
        )

    async def _persist_streamed_turn(
        self,
        *,
        ctx: _PreparedChat,
        caller_id: str,
        reply: str,
        done_data: dict[str, Any],
        agent_run_dict: dict[str, Any] | None = None,
    ) -> None:
        if self._memory_store is None or not ctx.thread_id:
            return
        mode = done_data.get("mode", "direct_answer")
        await self._memory_store.append_message(
            namespace=caller_id,
            message=ThreadMessageRecord(
                message_id=str(uuid.uuid4()),
                thread_id=ctx.thread_id,
                role="assistant",
                content=reply,
                mode=mode,
                routing_reasoning=done_data.get("routing_reasoning"),
                invoked_agent=done_data.get("invoked_agent"),
                tool_suite=done_data.get("tool_suite"),
                agent_run=agent_run_dict,
                total_tokens=done_data.get("total_tokens"),
                cache_read_tokens=done_data.get("cache_read_tokens"),
                total_ai_credits=done_data.get("total_ai_credits"),
                total_latency_ms=done_data.get("total_latency_ms"),
                warnings=done_data.get("warnings", []),
            ),
        )
        self._schedule_memory_extraction(
            ctx=ctx,
            caller_id=caller_id,
            reply=reply,
            invoked_agent=done_data.get("invoked_agent"),
            agent_output=agent_run_dict.get("output") if agent_run_dict else None,
        )

    def _schedule_memory_extraction(
        self,
        *,
        ctx: _PreparedChat,
        caller_id: str,
        reply: str,
        invoked_agent: str | None,
        agent_output: dict[str, Any] | None,
    ) -> None:
        if self._extractor is None or not ctx.use_memory:
            return
        task = asyncio.create_task(
            self._extractor.extract_and_store(
                namespace=caller_id,
                thread_id=ctx.thread_id,
                user_message=ctx.scrubbed_message,
                assistant_reply=reply,
                invoked_agent=invoked_agent,
                agent_output=agent_output,
            )
        )
        _BACKGROUND_TASKS.add(task)
        task.add_done_callback(_BACKGROUND_TASKS.discard)

    def _credits_for_usage(self, model_id: str, usage: TokenUsage) -> float:
        cost = estimate_cost_usd(model_id, usage, config_path=self._pricing_config_path)
        return estimate_ai_credits(cost, config_path=self._pricing_config_path)

    @staticmethod
    def _format_memories(memories: list[MemoryRecord]) -> list[dict[str, Any]] | None:
        if not memories:
            return None
        return [
            {
                "key": m.memory_key,
                "category": m.category,
                "content": m.content,
                "source_agent": m.source_agent,
            }
            for m in memories
        ]

    @classmethod
    def _synthesis_sections(cls, ctx: _PreparedChat, agent_run: Any) -> dict[str, Any]:
        return {
            "org_memory": cls._format_memories(ctx.memories),
            "user_input": ctx.scrubbed_message,
            "invoked_agent": agent_run.agent_name,
            "tool_suite": agent_run.tool_suite,
            "agent_output": agent_run.output,
            "agent_warnings": agent_run.warnings,
        }

    @staticmethod
    def _build_non_agent_response(
        *,
        ctx: _PreparedChat,
        reply: str,
        mode: str,
        reasoning: str,
        usage: TokenUsage,
        credits: float,
        prompt_version: str,
        started: float,
        warnings: list[str],
    ) -> ChatResponse:
        elapsed = round((time.perf_counter() - started) * 1000, 2)
        return ChatResponse(
            reply=reply,
            mode="clarify" if mode == "clarify" else "direct_answer",
            routing_reasoning=reasoning,
            thread_id=ctx.thread_id,
            router_tokens=usage.total_tokens,
            total_tokens=usage.total_tokens,
            cache_read_tokens=usage.cache_read_tokens,
            cache_write_tokens=usage.cache_write_tokens,
            total_ai_credits=credits,
            total_latency_ms=elapsed,
            memories_used=len(ctx.memories),
            prompt_version=prompt_version,
            warnings=warnings,
        )

    @staticmethod
    def _done_event(
        *,
        ctx: _PreparedChat,
        mode: str,
        reasoning: str,
        router_tokens: int,
        total_usage: TokenUsage,
        total_ai_credits: float,
        prompt_version: str,
        started: float,
        warnings: list[str],
        invoked_agent: str | None = None,
        tool_suite: str | None = None,
    ) -> dict[str, Any]:
        elapsed = round((time.perf_counter() - started) * 1000, 2)
        return {
            "event": "done",
            "data": {
                "thread_id": ctx.thread_id,
                "mode": mode,
                "routing_reasoning": reasoning,
                "invoked_agent": invoked_agent,
                "tool_suite": tool_suite,
                "router_tokens": router_tokens,
                "total_tokens": total_usage.total_tokens,
                "cache_read_tokens": total_usage.cache_read_tokens,
                "cache_write_tokens": total_usage.cache_write_tokens,
                "total_ai_credits": total_ai_credits,
                "total_latency_ms": elapsed,
                "memories_used": len(ctx.memories),
                "prompt_version": prompt_version,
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
