"""Central LangGraph StateGraph orchestrator shared across all GE3S tools."""

from __future__ import annotations

import contextlib
import time
import uuid
from typing import Any

from langgraph.graph import END, START, StateGraph
from langgraph.types import RetryPolicy

from ge3s_agents.core.exceptions import GE3SAgentError, ProviderTransientError
from ge3s_agents.core.logging import get_logger
from ge3s_agents.core.security import scrub_pii
from ge3s_agents.llm.base import LLMProvider, TokenUsage
from ge3s_agents.llm.pricing import estimate_ai_credits, estimate_cost_usd
from ge3s_agents.orchestration.registry import AgentRegistry
from ge3s_agents.orchestration.state import OrchestratorState, RunEnvelope, RunTelemetry
from ge3s_agents.orchestration.store import RunAuditRecord, RunLogStore

logger = get_logger(__name__)


class AgentOrchestrator:
    """Routes tasks to registered agents with PII scrubbing, retries, and audit logging."""

    def __init__(
        self,
        *,
        registry: AgentRegistry,
        llm: LLMProvider,
        store: RunLogStore,
        max_retries: int = 3,
        pricing_config_path: str | None = None,
    ) -> None:
        self._registry = registry
        self._llm = llm
        self._store = store
        self._pricing_config_path = pricing_config_path
        self._graph = self._compile_graph(max_retries=max_retries)

    def _compile_graph(self, *, max_retries: int) -> Any:
        builder: StateGraph[OrchestratorState] = StateGraph(OrchestratorState)
        retry_policy = RetryPolicy(
            max_attempts=max_retries,
            initial_interval=0.5,
            backoff_factor=2.0,
            max_interval=10.0,
            jitter=True,
            retry_on=ProviderTransientError,
        )

        builder.add_node("prepare", self._prepare_node)
        builder.add_node("execute", self._execute_node, retry_policy=retry_policy)
        builder.add_node("finalize", self._finalize_node)

        builder.add_edge(START, "prepare")
        builder.add_edge("prepare", "execute")
        builder.add_edge("execute", "finalize")
        builder.add_edge("finalize", END)
        return builder.compile()

    async def _prepare_node(self, state: OrchestratorState) -> dict[str, Any]:
        agent = self._registry.get(state["agent_name"])
        cleaned_payload, redactions = scrub_pii(state["raw_payload"])
        validated = agent.validate_input(cleaned_payload)
        return {
            "tool_suite": agent.tool_suite,
            "validated_payload": validated,
            "pii_redactions": redactions,
        }

    async def _execute_node(self, state: OrchestratorState) -> dict[str, Any]:
        agent = self._registry.get(state["agent_name"])
        result = await agent.execute(state["validated_payload"], self._llm)
        return {
            "output": result.output,
            "warnings": result.warnings,
            "usage": result.usage.model_dump(exclude={"total_tokens"}),
            "model_id": result.model_id,
            "provider": result.provider,
            "llm_calls": result.llm_calls,
        }

    async def _finalize_node(self, state: OrchestratorState) -> dict[str, Any]:
        latency_ms = round((time.perf_counter() - state["started_at"]) * 1000, 2)
        usage = TokenUsage.model_validate(state.get("usage", {}))
        cost_usd = estimate_cost_usd(
            state["model_id"],
            usage,
            config_path=self._pricing_config_path,
        )
        ai_credits = estimate_ai_credits(cost_usd, config_path=self._pricing_config_path)

        record = RunAuditRecord(
            run_id=state["run_id"],
            agent_name=state["agent_name"],
            tool_suite=state["tool_suite"],
            caller_id=state["caller_id"],
            status="succeeded",
            provider=state["provider"],
            model_id=state["model_id"],
            llm_calls=state.get("llm_calls", 0),
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            cost_usd=cost_usd,
            ai_credits=ai_credits,
            latency_ms=latency_ms,
            pii_redactions=state.get("pii_redactions", 0),
        )
        await self._store.save(record)
        logger.info(
            "agent_run_succeeded",
            run_id=record.run_id,
            agent_name=record.agent_name,
            model_id=record.model_id,
            tokens=usage.total_tokens,
            ai_credits=ai_credits,
            latency_ms=latency_ms,
            pii_redactions=record.pii_redactions,
        )
        return {
            "cost_usd": cost_usd,
            "ai_credits": ai_credits,
            "latency_ms": latency_ms,
        }

    async def invoke(
        self,
        *,
        agent_name: str,
        payload: dict[str, Any],
        caller_id: str = "internal",
    ) -> RunEnvelope:
        """Execute a registered agent through the LangGraph orchestration pipeline."""
        run_id = str(uuid.uuid4())
        started_at = time.perf_counter()
        initial_state: OrchestratorState = {
            "run_id": run_id,
            "agent_name": agent_name,
            "caller_id": caller_id,
            "raw_payload": payload,
            "started_at": started_at,
        }

        try:
            final_state = await self._graph.ainvoke(initial_state)
        except GE3SAgentError as exc:
            await self._record_failure(
                run_id=run_id,
                agent_name=agent_name,
                caller_id=caller_id,
                started_at=started_at,
                error_code=exc.error_code,
            )
            raise

        usage = TokenUsage.model_validate(final_state.get("usage", {}))
        telemetry = RunTelemetry(
            provider=final_state["provider"],
            model_id=final_state["model_id"],
            llm_calls=final_state.get("llm_calls", 0),
            usage=usage,
            cost_usd=final_state.get("cost_usd", 0.0),
            ai_credits=final_state.get("ai_credits", 0.0),
            latency_ms=final_state.get("latency_ms", 0.0),
            pii_redactions=final_state.get("pii_redactions", 0),
        )
        return RunEnvelope(
            run_id=run_id,
            agent_name=agent_name,
            tool_suite=final_state["tool_suite"],
            status="succeeded",
            output=final_state["output"],
            warnings=final_state.get("warnings", []),
            telemetry=telemetry,
        )

    async def _record_failure(
        self,
        *,
        run_id: str,
        agent_name: str,
        caller_id: str,
        started_at: float,
        error_code: str,
    ) -> None:
        latency_ms = round((time.perf_counter() - started_at) * 1000, 2)
        tool_suite = "unknown"
        with contextlib.suppress(GE3SAgentError):
            tool_suite = self._registry.get(agent_name).tool_suite

        record = RunAuditRecord(
            run_id=run_id,
            agent_name=agent_name,
            tool_suite=tool_suite,
            caller_id=caller_id,
            status="failed",
            latency_ms=latency_ms,
            error_code=error_code,
        )
        await self._store.save(record)
        logger.warning(
            "agent_run_failed",
            run_id=run_id,
            agent_name=agent_name,
            error_code=error_code,
            latency_ms=latency_ms,
        )
