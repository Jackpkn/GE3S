"""Agent #9: Sustainable Materials Supplier Screening Agent."""

from __future__ import annotations

import json
from dataclasses import asdict

from pydantic import BaseModel, Field

from ge3s_agents.agents.base import AgentExecutionResult, BaseAgent
from ge3s_agents.agents.materials.schemas import (
    SupplierRiskTier,
    SupplierScreeningRequest,
    SupplierScreeningResponse,
    SupplierScreeningResult,
)
from ge3s_agents.agents.materials.screening_rules import evaluate_supplier_rules
from ge3s_agents.core.exceptions import ProviderTransientError
from ge3s_agents.llm.base import LLMProvider

_SYSTEM_PROMPT = (
    "You are a sustainable procurement risk specialist screening suppliers against ESG and "
    "sustainability criteria for the GE3S Sustainable Materials platform. "
    "OUTPUT CONTRACT: Return exactly one entry in `results` for EVERY `supplier_id` provided, "
    "preserving `supplier_id` verbatim. Never invent supplier IDs. "
    "SCREENING RULES: Incorporate every deterministic pre-screen trigger alongside qualitative "
    "supplier notes. Respect `must_flag_for_review` and `baseline_risk_floor` as minimum floors, "
    "assign accurate `risk_tier` (low, moderate, high, critical), explain the risk concisely in "
    "`rationale`, list specific `due_diligence_actions`, and write a brief `executive_summary`."
)


class _LLMSupplierVerdict(BaseModel):
    supplier_id: str = Field(description="Exact supplier_id from input suppliers.")
    risk_tier: SupplierRiskTier
    risk_score: float = Field(ge=0.0, le=100.0)
    flag_for_review: bool
    additional_triggers: list[str] = Field(default_factory=list)
    rationale: str = Field(min_length=5, max_length=1000)
    due_diligence_actions: list[str] = Field(default_factory=list)


class _LLMSupplierScreeningReport(BaseModel):
    results: list[_LLMSupplierVerdict] = Field(min_length=1)
    executive_summary: str = Field(min_length=10, max_length=2000)


def _tier_floor(score: float, current: SupplierRiskTier) -> SupplierRiskTier:
    order: dict[SupplierRiskTier, int] = {"low": 0, "moderate": 1, "high": 2, "critical": 3}
    min_tier: SupplierRiskTier
    if score >= 80.0:
        min_tier = "critical"
    elif score >= 60.0:
        min_tier = "high"
    elif score >= 35.0:
        min_tier = "moderate"
    else:
        min_tier = "low"
    return current if order[current] >= order[min_tier] else min_tier


class SupplierScreeningAgent(BaseAgent[SupplierScreeningRequest, SupplierScreeningResponse]):
    """Screen supplier data against sustainability criteria and flag high-risk entries."""

    name = "materials.supplier_screening"
    tool_suite = "Sustainable Materials"
    description = (
        "Screen supplier profiles against sustainability criteria, certifications, sanctions, "
        "and carbon intensity, flagging high-risk suppliers for review."
    )
    priority = "Medium"
    phase = "Month 5-6"
    input_model = SupplierScreeningRequest
    output_model = SupplierScreeningResponse

    async def execute(
        self,
        payload: SupplierScreeningRequest,
        llm: LLMProvider,
    ) -> AgentExecutionResult:
        pre_by_id = {
            s.supplier_id: evaluate_supplier_rules(s, payload.criteria) for s in payload.suppliers
        }
        sup_by_id = {s.supplier_id: s for s in payload.suppliers}

        user_prompt = json.dumps(
            {
                "organization_label": payload.organization_label,
                "criteria": payload.criteria.model_dump(),
                "suppliers": [s.model_dump() for s in payload.suppliers],
                "deterministic_prescreen": [asdict(p) for p in pre_by_id.values()],
            },
            indent=2,
        )

        max_tokens = min(6144, max(3072, len(payload.suppliers) * 700))
        llm_res = await llm.generate_structured(
            system_prompt=_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            response_model=_LLMSupplierScreeningReport,
            tier="fast",
            max_tokens=max_tokens,
            temperature=0.0,
        )

        warnings: list[str] = []
        verdicts_by_id: dict[str, _LLMSupplierVerdict] = {}
        for verdict in llm_res.parsed.results:
            if verdict.supplier_id not in sup_by_id:
                warnings.append(
                    f"LLM returned unverified supplier_id '{verdict.supplier_id}'; ignored."
                )
                continue
            verdicts_by_id[verdict.supplier_id] = verdict

        missing_ids = [sid for sid in sup_by_id if sid not in verdicts_by_id]
        if missing_ids:
            raise ProviderTransientError(
                f"LLM omitted required supplier screening verdicts: {', '.join(missing_ids)}"
            )

        results: list[SupplierScreeningResult] = []
        for sup in payload.suppliers:
            pre = pre_by_id[sup.supplier_id]
            verdict = verdicts_by_id[sup.supplier_id]
            score = max(pre.baseline_risk_floor, round(verdict.risk_score, 1))
            tier = _tier_floor(score, verdict.risk_tier)
            flagged = pre.must_flag_for_review or verdict.flag_for_review or tier in (
                "high",
                "critical",
            )
            merged_triggers = list(dict.fromkeys([*pre.triggers, *verdict.additional_triggers]))

            results.append(
                SupplierScreeningResult(
                    supplier_id=sup.supplier_id,
                    supplier_label=sup.supplier_label,
                    risk_tier=tier,
                    risk_score=score,
                    flag_for_review=flagged,
                    triggered_criteria=merged_triggers,
                    rationale=verdict.rationale,
                    due_diligence_actions=verdict.due_diligence_actions,
                )
            )

        flagged_count = sum(1 for r in results if r.flag_for_review)
        high_crit = sum(1 for r in results if r.risk_tier in ("high", "critical"))

        response = SupplierScreeningResponse(
            total_suppliers=len(results),
            flagged_for_review_count=flagged_count,
            high_or_critical_count=high_crit,
            results=results,
            executive_summary=llm_res.parsed.executive_summary,
        )
        return AgentExecutionResult(
            output=response.model_dump(),
            usage=llm_res.usage,
            model_id=llm_res.model_id,
            provider=llm_res.provider,
            llm_calls=1,
            warnings=warnings,
        )
