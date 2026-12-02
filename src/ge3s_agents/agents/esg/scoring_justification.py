"""Agent #8: ESG Scoring Justification Agent (evidence-grounded score rationales)."""

from __future__ import annotations

import json
from collections import defaultdict

from pydantic import BaseModel, Field

from ge3s_agents.agents.base import AgentExecutionResult, BaseAgent
from ge3s_agents.agents.esg.justification_schemas import (
    ESGScoreInput,
    ScoreJustificationItem,
    ScoringJustificationRequest,
    ScoringJustificationResponse,
)
from ge3s_agents.core.exceptions import ProviderTransientError
from ge3s_agents.llm.base import LLMProvider

_SYSTEM_PROMPT = (
    "You are a senior ESG rating analyst drafting auditable score rationales for the GE3S ESG "
    "Rating & Scoring platform. "
    "OUTPUT CONTRACT: Return exactly one entry in `justifications` for EVERY `criterion_id` "
    "provided, preserving `criterion_id` verbatim. Cite ONLY exact `evidence_id` values present "
    "in that criterion's `evidence` array — never fabricate evidence IDs or claims not supported "
    "by the submitted evidence. Explain concisely why the assigned score was achieved, list key "
    "`strengths`, `weaknesses`, one concrete `improvement_lever`, and a crisp `executive_summary`."
)


class _LLMJustificationItem(BaseModel):
    criterion_id: str = Field(description="Exact criterion_id from input scores.")
    cited_evidence_ids: list[str] = Field(default_factory=list)
    strengths: list[str] = Field(default_factory=list)
    weaknesses: list[str] = Field(default_factory=list)
    rationale: str = Field(min_length=10, max_length=1200)
    improvement_lever: str = Field(min_length=5, max_length=600)


class _LLMJustificationReport(BaseModel):
    justifications: list[_LLMJustificationItem] = Field(min_length=1)
    executive_summary: str = Field(min_length=10, max_length=2000)


def compute_score_rollups(scores: list[ESGScoreInput]) -> tuple[float, dict[str, float]]:
    """Deterministically calculate weighted overall score and per-pillar averages."""
    by_pillar: dict[str, list[float]] = defaultdict(list)
    for item in scores:
        pct = (item.score / item.max_score) * 100.0
        by_pillar[item.pillar].append(pct)

    pillar_averages = {
        pillar: round(sum(vals) / len(vals), 2) for pillar, vals in sorted(by_pillar.items())
    }

    has_weights = all(item.weight_pct is not None for item in scores)
    total_weight = sum(item.weight_pct or 0.0 for item in scores)
    if has_weights and total_weight > 0:
        weighted = sum(
            ((item.score / item.max_score) * 100.0) * (item.weight_pct or 0.0) for item in scores
        )
        overall = round(weighted / total_weight, 2)
    else:
        pcts = [(item.score / item.max_score) * 100.0 for item in scores]
        overall = round(sum(pcts) / len(pcts), 2)

    return overall, pillar_averages


class ScoringJustificationAgent(
    BaseAgent[ScoringJustificationRequest, ScoringJustificationResponse]
):
    """Auto-draft evidence-backed rationale text for each ESG rating score."""

    name = "esg.scoring_justification"
    tool_suite = "ESG Rating"
    description = (
        "Auto-draft auditable rationale text for each ESG score strictly grounded in "
        "submitted client evidence."
    )
    priority = "Medium"
    phase = "Month 4-6"
    input_model = ScoringJustificationRequest
    output_model = ScoringJustificationResponse

    async def execute(
        self,
        payload: ScoringJustificationRequest,
        llm: LLMProvider,
    ) -> AgentExecutionResult:
        overall, pillar_avgs = compute_score_rollups(payload.scores)
        by_criterion = {item.criterion_id: item for item in payload.scores}

        user_prompt = json.dumps(
            {
                "organization_label": payload.organization_label,
                "reporting_year": payload.reporting_year,
                "rating_methodology": payload.rating_methodology,
                "computed_rollups": {
                    "weighted_overall_score": overall,
                    "pillar_averages": pillar_avgs,
                },
                "scores": [item.model_dump() for item in payload.scores],
            },
            indent=2,
        )

        max_tokens = min(6144, max(3072, len(payload.scores) * 800))
        llm_res = await llm.generate_structured(
            system_prompt=_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            response_model=_LLMJustificationReport,
            tier="standard",
            max_tokens=max_tokens,
            temperature=0.0,
        )

        warnings: list[str] = []
        draft_by_id: dict[str, _LLMJustificationItem] = {}
        for draft in llm_res.parsed.justifications:
            if draft.criterion_id not in by_criterion:
                warnings.append(
                    f"LLM returned unverified criterion_id '{draft.criterion_id}'; ignored."
                )
                continue
            draft_by_id[draft.criterion_id] = draft

        missing_ids = [cid for cid in by_criterion if cid not in draft_by_id]
        if missing_ids:
            raise ProviderTransientError(
                f"LLM omitted required ESG score justifications: {', '.join(missing_ids)}"
            )

        unverified_evidence: list[str] = []
        justifications: list[ScoreJustificationItem] = []

        for score_in in payload.scores:
            draft = draft_by_id[score_in.criterion_id]
            allowed_ev = {ev.evidence_id for ev in score_in.evidence}
            valid_cited: list[str] = []
            for ev_id in draft.cited_evidence_ids:
                if ev_id in allowed_ev:
                    valid_cited.append(ev_id)
                elif ev_id not in unverified_evidence:
                    unverified_evidence.append(ev_id)

            justifications.append(
                ScoreJustificationItem(
                    criterion_id=score_in.criterion_id,
                    pillar=score_in.pillar,
                    criterion_name=score_in.criterion_name,
                    score=score_in.score,
                    max_score=score_in.max_score,
                    cited_evidence_ids=valid_cited,
                    strengths=draft.strengths,
                    weaknesses=draft.weaknesses,
                    rationale=draft.rationale,
                    improvement_lever=draft.improvement_lever,
                )
            )

        if unverified_evidence:
            warnings.append(
                f"LLM cited unverified evidence_id(s): {', '.join(unverified_evidence)}"
            )

        response = ScoringJustificationResponse(
            reporting_year=payload.reporting_year,
            weighted_overall_score=overall,
            pillar_averages=pillar_avgs,
            justifications=justifications,
            evidence_grounding_verified=len(unverified_evidence) == 0,
            unverified_evidence_ids=unverified_evidence,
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
