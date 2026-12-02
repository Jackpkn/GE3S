"""Agent #1: GHG Report Narrative Agent with deterministic numeric grounding."""

from __future__ import annotations

import json

from pydantic import BaseModel, Field

from ge3s_agents.agents.base import AgentExecutionResult, BaseAgent
from ge3s_agents.agents.ghg.grounding import build_allowed_numbers, verify_numeric_grounding
from ge3s_agents.agents.ghg.schemas import (
    NarrativeSection,
    ReportNarrativeRequest,
    ReportNarrativeResponse,
)
from ge3s_agents.core.exceptions import ProviderTransientError
from ge3s_agents.llm.base import LLMProvider

_SYSTEM_PROMPT = (
    "You are a senior sustainability reporting analyst drafting section-by-section GHG report "
    "commentary for the GE3S GHG Accounting platform. "
    "OUTPUT CONTRACT: Return exactly one object in `sections` for EVERY item in "
    "`requested_sections`, keeping each `section_id` string verbatim. "
    "STRICT GROUNDING RULES: Cite ONLY exact numeric values present in `computed_metrics` and "
    "`input_data`. Do NOT compute new ratios, target-progress percentages, differences, or "
    "invented benchmarks. Keep prose concise, auditable, and aligned with the GHG Protocol."
)


class _LLMNarrativeDraft(BaseModel):
    sections: list[NarrativeSection] = Field(min_length=1)


class ReportNarrativeAgent(BaseAgent[ReportNarrativeRequest, ReportNarrativeResponse]):
    """Generate section-by-section written commentary from structured GHG emissions data."""

    name = "ghg.report_narrative"
    tool_suite = "GHG Accounting"
    description = "Generate section-by-section grounded written commentary from GHG emissions data."
    priority = "High"
    phase = "Month 1-2"
    input_model = ReportNarrativeRequest
    output_model = ReportNarrativeResponse

    async def execute(
        self,
        payload: ReportNarrativeRequest,
        llm: LLMProvider,
    ) -> AgentExecutionResult:
        total = round(payload.scope_1_tco2e + payload.scope_2_tco2e + payload.scope_3_tco2e, 4)
        s1_pct = round((payload.scope_1_tco2e / total) * 100.0, 2) if total > 0 else 0.0
        s2_pct = round((payload.scope_2_tco2e / total) * 100.0, 2) if total > 0 else 0.0
        s3_pct = round((payload.scope_3_tco2e / total) * 100.0, 2) if total > 0 else 0.0

        yoy_pct: float | None = None
        if payload.prior_year_total_tco2e is not None:
            yoy_pct = round(
                ((total - payload.prior_year_total_tco2e) / payload.prior_year_total_tco2e) * 100.0,
                2,
            )

        scope_totals = {
            "Scope 1": payload.scope_1_tco2e,
            "Scope 2": payload.scope_2_tco2e,
            "Scope 3": payload.scope_3_tco2e,
        }
        sorted_hotspots = sorted(payload.breakdowns, key=lambda b: b.tco2e, reverse=True)
        enriched_hotspots = []
        for item in sorted_hotspots[:5]:
            s_tot = scope_totals.get(item.scope, 0.0)
            enriched_hotspots.append(
                {
                    **item.model_dump(),
                    "share_of_total_pct": round((item.tco2e / total) * 100.0, 2) if total else 0.0,
                    "share_of_scope_pct": round((item.tco2e / s_tot) * 100.0, 2) if s_tot else 0.0,
                }
            )
        computed_metrics = {
            "total_tco2e": total,
            "scope_1_share_pct": s1_pct,
            "scope_2_share_pct": s2_pct,
            "scope_3_share_pct": s3_pct,
            "yoy_change_pct": yoy_pct,
            "top_hotspots": enriched_hotspots,
        }

        user_prompt = json.dumps(
            {
                "requested_sections": payload.sections,
                "audience": payload.audience,
                "computed_metrics": computed_metrics,
                "input_data": payload.model_dump(),
            },
            indent=2,
        )

        llm_res = await llm.generate_structured(
            system_prompt=_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            response_model=_LLMNarrativeDraft,
            tier="standard",
            max_tokens=2048,
            temperature=0.0,
        )

        returned_ids = {sec.section_id for sec in llm_res.parsed.sections}
        missing_sections = [s for s in payload.sections if s not in returned_ids]
        if missing_sections:
            raise ProviderTransientError(
                f"LLM omitted required narrative sections: {', '.join(missing_sections)}"
            )

        allowed = build_allowed_numbers(
            payload,
            total_tco2e=total,
            scope_shares=(s1_pct, s2_pct, s3_pct),
            yoy_change_pct=yoy_pct,
        )
        grounded, ungrounded = verify_numeric_grounding(llm_res.parsed.sections, allowed)

        warnings: list[str] = []
        if not grounded:
            warnings.append(
                f"Numeric grounding check flagged unverified values: {', '.join(ungrounded)}"
            )

        response = ReportNarrativeResponse(
            reporting_year=payload.reporting_year,
            total_tco2e=total,
            scope_1_share_pct=s1_pct,
            scope_2_share_pct=s2_pct,
            scope_3_share_pct=s3_pct,
            yoy_change_pct=yoy_pct,
            sections=llm_res.parsed.sections,
            grounding_verified=grounded,
            ungrounded_numbers=ungrounded,
        )
        return AgentExecutionResult(
            output=response.model_dump(),
            usage=llm_res.usage,
            model_id=llm_res.model_id,
            provider=llm_res.provider,
            llm_calls=1,
            warnings=warnings,
        )
