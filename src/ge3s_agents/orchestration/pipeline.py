"""End-to-end SDM -> GHG multi-agent LangGraph pipeline with validation gate."""

from __future__ import annotations

import time
from collections import defaultdict
from typing import Any, Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from ge3s_agents.orchestration.graph import AgentOrchestrator
from ge3s_agents.orchestration.state import RunEnvelope


class SDMToGHGPipelineRequest(BaseModel):
    """Input payload running raw client records from SDM ingestion to GHG narrative."""

    organization_label: str = Field(default="Client Entity (Anonymised)", max_length=120)
    reporting_year: int = Field(default=2024, ge=2015, le=2030)
    records: list[dict[str, Any]] = Field(min_length=1, max_length=200)
    audience: Literal["executive", "regulatory", "technical"] = "executive"
    sections: list[str] = Field(
        default_factory=lambda: ["executive_summary", "scope_1_analysis", "scope_2_analysis"]
    )
    source_layer: str = Field(default="ge3s_ai_conversational", max_length=80)


class PipelineStageSummary(BaseModel):
    """Per-stage telemetry summary inside a multi-agent workflow."""

    stage: str
    agent_name: str
    run_id: str
    tokens: int = Field(ge=0)
    ai_credits: float = Field(ge=0.0)
    latency_ms: float = Field(ge=0.0)


class SDMToGHGPipelineResponse(BaseModel):
    """Structured result of the gated SDM -> GHG multi-agent workflow."""

    status: Literal["completed", "blocked_at_validation"]
    normalisation: dict[str, Any]
    validation: dict[str, Any]
    emission_factors: list[dict[str, Any]] = Field(default_factory=list)
    narrative: dict[str, Any] | None = None
    stages: list[PipelineStageSummary]
    total_tokens: int = Field(ge=0)
    total_ai_credits: float = Field(ge=0.0)
    total_latency_ms: float = Field(ge=0.0)


class _PipelineState(TypedDict, total=False):
    request: SDMToGHGPipelineRequest
    caller_id: str
    normalisation: dict[str, Any]
    normalised_records: list[dict[str, Any]]
    validation: dict[str, Any]
    ready_for_reporting: bool
    emission_factors: list[dict[str, Any]]
    narrative: dict[str, Any] | None
    stages: list[dict[str, Any]]


def _stage_entry(stage: str, run: RunEnvelope) -> dict[str, Any]:
    return PipelineStageSummary(
        stage=stage,
        agent_name=run.agent_name,
        run_id=run.run_id,
        tokens=run.telemetry.usage.total_tokens,
        ai_credits=run.telemetry.ai_credits,
        latency_ms=run.telemetry.latency_ms,
    ).model_dump()


class SDMToGHGPipeline:
    """Chains SDM Normalise -> SDM Validate -> (gate) -> GHG EF Select -> Report Narrative."""

    def __init__(self, orchestrator: AgentOrchestrator) -> None:
        self._orchestrator = orchestrator
        self._graph = self._compile()

    def _compile(self) -> Any:
        builder: StateGraph[_PipelineState] = StateGraph(_PipelineState)
        builder.add_node("normalise", self._normalise_node)
        builder.add_node("validate", self._validate_node)
        builder.add_node("select_factors", self._select_factors_node)
        builder.add_node("draft_narrative", self._draft_narrative_node)

        builder.add_edge(START, "normalise")
        builder.add_edge("normalise", "validate")
        builder.add_conditional_edges(
            "validate",
            self._route_after_validation,
            {"proceed": "select_factors", "block": END},
        )
        builder.add_edge("select_factors", "draft_narrative")
        builder.add_edge("draft_narrative", END)
        return builder.compile()

    @staticmethod
    def _route_after_validation(state: _PipelineState) -> Literal["proceed", "block"]:
        return "proceed" if state.get("ready_for_reporting") else "block"

    async def _normalise_node(self, state: _PipelineState) -> dict[str, Any]:
        req = state["request"]
        run = await self._orchestrator.invoke(
            agent_name="sdm.data_normalisation",
            payload={"records": req.records},
            caller_id=state["caller_id"],
        )
        norm_rows = [item["normalized"] for item in run.output.get("records", [])]
        return {
            "normalisation": run.output,
            "normalised_records": norm_rows,
            "stages": [*state.get("stages", []), _stage_entry("normalise", run)],
        }

    async def _validate_node(self, state: _PipelineState) -> dict[str, Any]:
        run = await self._orchestrator.invoke(
            agent_name="sdm.data_validation",
            payload={"records": state["normalised_records"]},
            caller_id=state["caller_id"],
        )
        return {
            "validation": run.output,
            "ready_for_reporting": bool(run.output.get("ready_for_reporting", False)),
            "stages": [*state.get("stages", []), _stage_entry("validate", run)],
        }

    async def _select_factors_node(self, state: _PipelineState) -> dict[str, Any]:
        req = state["request"]
        ef_outputs: list[dict[str, Any]] = []
        stages = list(state.get("stages", []))

        for row in state["normalised_records"]:
            kpi = row.get("kpi_name", "activity")
            site = row.get("facility_id", "site")
            ef_payload = {
                "activity_description": f"{kpi} at {site}",
                "fuel_type": str(row.get("kpi_name", "grid_electricity")),
                "region": str(row.get("region", "GLOBAL")),
                "year": req.reporting_year,
                "quantity": row.get("value"),
                "unit": row.get("unit"),
            }
            if row.get("scope") in ("Scope 1", "Scope 2", "Scope 3"):
                ef_payload["scope_hint"] = row["scope"]

            run = await self._orchestrator.invoke(
                agent_name="ghg.emission_factor_selector",
                payload=ef_payload,
                caller_id=state["caller_id"],
            )
            ef_outputs.append(run.output)
            stages.append(_stage_entry("select_factor", run))

        return {"emission_factors": ef_outputs, "stages": stages}

    async def _draft_narrative_node(self, state: _PipelineState) -> dict[str, Any]:
        req = state["request"]
        scope_totals: dict[str, float] = defaultdict(float)
        category_totals: dict[tuple[str, str], float] = defaultdict(float)

        for ef in state.get("emission_factors", []):
            tco2e = float(ef.get("calculated_tco2e") or 0.0)
            factor = ef.get("matched_factor", {})
            scope = str(factor.get("scope", "Scope 1"))
            category = str(factor.get("fuel_type", "general"))
            scope_totals[scope] += tco2e
            category_totals[(category, scope)] += tco2e

        breakdowns = [
            {"category": cat, "scope": scope, "tco2e": round(val, 4)}
            for (cat, scope), val in sorted(category_totals.items())
        ]
        narrative_payload = {
            "organization_label": req.organization_label,
            "reporting_year": req.reporting_year,
            "scope_1_tco2e": round(scope_totals["Scope 1"], 4),
            "scope_2_tco2e": round(scope_totals["Scope 2"], 4),
            "scope_3_tco2e": round(scope_totals["Scope 3"], 4),
            "breakdowns": breakdowns,
            "audience": req.audience,
            "sections": req.sections,
        }
        run = await self._orchestrator.invoke(
            agent_name="ghg.report_narrative",
            payload=narrative_payload,
            caller_id=state["caller_id"],
        )
        return {
            "narrative": run.output,
            "stages": [*state.get("stages", []), _stage_entry("draft_narrative", run)],
        }

    async def run(
        self,
        request: SDMToGHGPipelineRequest,
        *,
        caller_id: str = "internal",
    ) -> SDMToGHGPipelineResponse:
        """Execute the end-to-end gated SDM -> GHG LangGraph workflow."""
        start = time.perf_counter()
        final = await self._graph.ainvoke(
            {"request": request, "caller_id": caller_id, "stages": []}
        )
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        stages = [PipelineStageSummary.model_validate(s) for s in final.get("stages", [])]
        status: Literal["completed", "blocked_at_validation"] = (
            "completed" if final.get("ready_for_reporting") else "blocked_at_validation"
        )

        return SDMToGHGPipelineResponse(
            status=status,
            normalisation=final["normalisation"],
            validation=final["validation"],
            emission_factors=final.get("emission_factors", []),
            narrative=final.get("narrative"),
            stages=stages,
            total_tokens=sum(s.tokens for s in stages),
            total_ai_credits=round(sum(s.ai_credits for s in stages), 4),
            total_latency_ms=elapsed_ms,
        )
