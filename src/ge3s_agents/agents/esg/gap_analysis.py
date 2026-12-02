"""Agent #5: ESG Gap Analysis Agent (GRI, SASB, ESRS disclosure benchmarking)."""

from __future__ import annotations

import json

from pydantic import BaseModel, Field

from ge3s_agents.agents.base import AgentExecutionResult, BaseAgent
from ge3s_agents.agents.esg.catalog import (
    ESGFrameworkRepository,
    JsonESGFrameworkRepository,
    compute_framework_scores,
)
from ge3s_agents.agents.esg.schemas import (
    ComplianceStatus,
    DisclosureRequirement,
    GapAnalysisRequest,
    GapAnalysisResponse,
    GapPriority,
    RequirementGapItem,
)
from ge3s_agents.core.exceptions import ProviderTransientError, ValidationFailedError
from ge3s_agents.llm.base import LLMProvider

_SYSTEM_PROMPT = (
    "You are an ESG assurance specialist benchmarking client sustainability disclosures against "
    "official GRI, SASB, and ESRS requirements for the GE3S ESG Rating platform. "
    "OUTPUT CONTRACT: Return exactly one assessment entry for EVERY `requirement_id` provided in "
    "`requirements`, preserving each `requirement_id` verbatim. Never invent requirement IDs. "
    "ASSESSMENT RULES: Compare each requirement's `required_elements` strictly against "
    "`client_responses`. Mark `compliant` only when all core required elements are evidenced; "
    "mark `partial` when some elements are covered and list exact `missing_elements`; mark "
    "`missing` when no relevant disclosure was submitted. Assign realistic `priority` (critical "
    "for missing mandatory disclosures, high for partial mandatory, medium/low for voluntary or "
    "compliant items) and write actionable `recommended_action` plus a concise `executive_summary`."
)


class _LLMRequirementAssessment(BaseModel):
    requirement_id: str = Field(description="Exact requirement_id from the provided catalog.")
    status: ComplianceStatus
    priority: GapPriority
    matched_topics: list[str] = Field(default_factory=list)
    missing_elements: list[str] = Field(default_factory=list)
    rationale: str = Field(min_length=5, max_length=1000)
    recommended_action: str = Field(min_length=5, max_length=1000)


class _LLMGapEvaluation(BaseModel):
    assessments: list[_LLMRequirementAssessment] = Field(min_length=1)
    executive_summary: str = Field(min_length=10, max_length=2000)


class GapAnalysisAgent(BaseAgent[GapAnalysisRequest, GapAnalysisResponse]):
    """Compare client responses against GRI, SASB, and ESRS requirements and build gap reports."""

    name = "esg.gap_analysis"
    tool_suite = "ESG Rating"
    description = (
        "Benchmark client ESG disclosures against GRI, SASB, and ESRS requirements and produce "
        "prioritised gap reports."
    )
    priority = "High"
    phase = "Month 3-4"
    input_model = GapAnalysisRequest
    output_model = GapAnalysisResponse

    def __init__(self, repository: ESGFrameworkRepository | None = None) -> None:
        self._repository = repository or JsonESGFrameworkRepository()

    async def execute(
        self,
        payload: GapAnalysisRequest,
        llm: LLMProvider,
    ) -> AgentExecutionResult:
        requirements = self._repository.list_requirements(
            frameworks=payload.frameworks,
            pillars=payload.pillars,
        )
        if not requirements:
            raise ValidationFailedError(
                "No ESG disclosure requirements matched the requested frameworks and pillars."
            )

        req_by_id: dict[str, DisclosureRequirement] = {r.requirement_id: r for r in requirements}
        user_prompt = json.dumps(
            {
                "organization_label": payload.organization_label,
                "reporting_year": payload.reporting_year,
                "industry_sector": payload.industry_sector,
                "requirements": [r.model_dump() for r in requirements],
                "client_responses": [c.model_dump() for c in payload.client_responses],
            },
            indent=2,
        )

        llm_res = await llm.generate_structured(
            system_prompt=_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            response_model=_LLMGapEvaluation,
            tier="standard",
            max_tokens=3072,
            temperature=0.0,
        )

        evaluation = llm_res.parsed
        warnings: list[str] = []
        assessed_by_id: dict[str, _LLMRequirementAssessment] = {}

        for item in evaluation.assessments:
            if item.requirement_id not in req_by_id:
                warnings.append(
                    f"LLM returned unverified requirement_id '{item.requirement_id}'; ignored."
                )
                continue
            assessed_by_id[item.requirement_id] = item

        missing_ids = [rid for rid in req_by_id if rid not in assessed_by_id]
        if missing_ids:
            raise ProviderTransientError(
                f"LLM omitted required ESG assessments: {', '.join(missing_ids)}"
            )

        gaps: list[RequirementGapItem] = []
        for req in requirements:
            verdict = assessed_by_id[req.requirement_id]
            gaps.append(
                RequirementGapItem(
                    requirement_id=req.requirement_id,
                    framework=req.framework,
                    code=req.code,
                    pillar=req.pillar,
                    title=req.title,
                    mandatory=req.mandatory,
                    status=verdict.status,
                    priority=verdict.priority,
                    matched_topics=verdict.matched_topics,
                    missing_elements=verdict.missing_elements,
                    rationale=verdict.rationale,
                    recommended_action=verdict.recommended_action,
                )
            )

        frameworks_eval = list(dict.fromkeys(payload.frameworks))
        overall_pct, framework_scores = compute_framework_scores(gaps, frameworks_eval)

        response = GapAnalysisResponse(
            reporting_year=payload.reporting_year,
            frameworks_evaluated=frameworks_eval,
            overall_readiness_pct=overall_pct,
            framework_scores=framework_scores,
            gaps=gaps,
            executive_summary=evaluation.executive_summary,
        )
        return AgentExecutionResult(
            output=response.model_dump(),
            usage=llm_res.usage,
            model_id=llm_res.model_id,
            provider=llm_res.provider,
            llm_calls=1,
            warnings=warnings,
        )
