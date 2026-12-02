"""Agent #7: Climate Regulatory Radar Agent (CBAM, UAE GHG law, TCFD exposure monitoring)."""

from __future__ import annotations

import json

from pydantic import BaseModel, Field

from ge3s_agents.agents.base import AgentExecutionResult, BaseAgent
from ge3s_agents.agents.climate.repositories import (
    JsonRegulatoryFeedRepository,
    RegulatoryFeedRepository,
)
from ge3s_agents.agents.climate.schemas import (
    RegulatoryExposureFlag,
    RegulatoryFeedItem,
    RegulatoryRadarRequest,
    RegulatoryRadarResponse,
    RiskLevel,
)
from ge3s_agents.core.exceptions import ProviderTransientError, ValidationFailedError
from ge3s_agents.llm.base import LLMProvider

_SYSTEM_PROMPT = (
    "You are a climate regulatory compliance specialist screening a client's geographic, sector, "
    "export, and emissions profile against monitored regulatory feeds (such as EU CBAM, UAE GHG "
    "Law, TCFD/IFRS S2, CSRD, and CCTS) for GE3S Climate Risk Assessment. "
    "OUTPUT CONTRACT: Return exactly one evaluation entry for EVERY `regulation_id` present in "
    "`monitored_regulations`, preserving `regulation_id` verbatim. Never invent regulation IDs. "
    "SCREENING RULES: Mark `applicable=true` whenever the client's operating_regions, "
    "export_markets, product_categories, industry_sector, or listed status triggers the "
    "regulation (for example, exporting steel/aluminium/cement to EU triggers EU CBAM; operating "
    "in UAE triggers UAE GHG Law). Provide specific `triggers`, `impact_rationale`, concrete "
    "`recommended_actions`, and a concise `executive_summary`."
)


class _LLMRegulationVerdict(BaseModel):
    regulation_id: str = Field(description="Exact regulation_id from monitored_regulations.")
    applicable: bool
    exposure_level: RiskLevel
    triggers: list[str] = Field(default_factory=list)
    impact_rationale: str = Field(min_length=5, max_length=1000)
    recommended_actions: list[str] = Field(default_factory=list)


class _LLMRegulatoryRadarResult(BaseModel):
    exposures: list[_LLMRegulationVerdict] = Field(min_length=1)
    executive_summary: str = Field(min_length=10, max_length=2000)


class RegulatoryRadarAgent(BaseAgent[RegulatoryRadarRequest, RegulatoryRadarResponse]):
    """Monitor regulatory feeds (CBAM, UAE GHG law, TCFD) and flag client exposure."""

    name = "climate.regulatory_radar"
    tool_suite = "Climate Risk"
    description = (
        "Screen client operations and export exposure against climate regulations "
        "(CBAM, UAE GHG law, TCFD) and flag compliance obligations."
    )
    priority = "Medium"
    phase = "Month 4-5"
    input_model = RegulatoryRadarRequest
    output_model = RegulatoryRadarResponse

    def __init__(self, repository: RegulatoryFeedRepository | None = None) -> None:
        self._repository = repository or JsonRegulatoryFeedRepository()

    async def execute(
        self,
        payload: RegulatoryRadarRequest,
        llm: LLMProvider,
    ) -> AgentExecutionResult:
        merged_by_id: dict[str, RegulatoryFeedItem] = {
            item.regulation_id: item
            for item in self._repository.list_items(jurisdictions=payload.jurisdictions)
        }
        for live_item in payload.extra_feed_items:
            merged_by_id[live_item.regulation_id] = live_item

        if not merged_by_id:
            raise ValidationFailedError(
                "No regulatory feed entries matched the requested jurisdictions."
            )

        monitored = list(merged_by_id.values())
        user_prompt = json.dumps(
            {
                "client_profile": payload.client_profile.model_dump(),
                "monitored_regulations": [item.model_dump() for item in monitored],
            },
            indent=2,
        )

        max_tokens = min(6144, max(3584, len(monitored) * 700))

        llm_res = await llm.generate_structured(
            system_prompt=_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            response_model=_LLMRegulatoryRadarResult,
            tier="fast",
            max_tokens=max_tokens,
            temperature=0.0,
        )

        warnings: list[str] = []
        verdicts_by_id: dict[str, _LLMRegulationVerdict] = {}
        for verdict in llm_res.parsed.exposures:
            if verdict.regulation_id not in merged_by_id:
                warnings.append(
                    f"LLM returned unverified regulation_id '{verdict.regulation_id}'; ignored."
                )
                continue
            verdicts_by_id[verdict.regulation_id] = verdict

        missing_ids = [rid for rid in merged_by_id if rid not in verdicts_by_id]
        if missing_ids:
            raise ProviderTransientError(
                f"LLM omitted required regulatory evaluations: {', '.join(missing_ids)}"
            )

        exposures: list[RegulatoryExposureFlag] = []
        for reg in monitored:
            v = verdicts_by_id[reg.regulation_id]
            exposures.append(
                RegulatoryExposureFlag(
                    regulation_id=reg.regulation_id,
                    regulation_name=reg.name,
                    jurisdiction=reg.jurisdiction,
                    effective_date=reg.effective_date,
                    applicable=v.applicable,
                    exposure_level=v.exposure_level,
                    triggers=v.triggers,
                    impact_rationale=v.impact_rationale,
                    recommended_actions=v.recommended_actions,
                )
            )

        flagged_count = sum(1 for e in exposures if e.applicable)
        high_severe = sum(
            1 for e in exposures if e.applicable and e.exposure_level in ("high", "severe")
        )

        response = RegulatoryRadarResponse(
            total_regulations_monitored=len(exposures),
            flagged_exposure_count=flagged_count,
            high_or_severe_count=high_severe,
            exposures=exposures,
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
