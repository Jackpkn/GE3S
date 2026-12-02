"""Agent #6: Climate Risk Scenario Agent (IPCC AR6 physical & transition exposure)."""

from __future__ import annotations

import json

from pydantic import BaseModel, Field

from ge3s_agents.agents.base import AgentExecutionResult, BaseAgent
from ge3s_agents.agents.climate.repositories import (
    ClimateScenarioRepository,
    JsonClimateScenarioRepository,
    summarize_portfolio_risk,
)
from ge3s_agents.agents.climate.schemas import (
    AssetScenarioAssessment,
    RiskScenarioRequest,
    RiskScenarioResponse,
)
from ge3s_agents.core.exceptions import ProviderTransientError
from ge3s_agents.llm.base import LLMProvider

_SYSTEM_PROMPT = (
    "You are a climate risk analyst mapping physical and transition risk exposure for client "
    "assets under IPCC AR6 SSP scenarios for the GE3S Climate Risk Assessment platform. "
    "OUTPUT CONTRACT: Return exactly one entry in `assessments` for EVERY combination of "
    "(asset_id, scenario, time_horizon) requested, preserving each `asset_id` verbatim. Never "
    "invent asset IDs. Ground hazard exposure scores (0-100) in the provided IPCC warming "
    "projections, scenario multipliers, regional hazard baselines, and asset traits (coastal, "
    "water_intensive, asset_type, annual_tco2e). Include the top 2-3 most material hazards per "
    "assessment with crisp 1-sentence impact_summary and adaptation_measure, plus a concise "
    "portfolio executive_summary."
)


class _LLMRiskScenarioResult(BaseModel):
    assessments: list[AssetScenarioAssessment] = Field(min_length=1)
    executive_summary: str = Field(min_length=10, max_length=2000)


class RiskScenarioAgent(BaseAgent[RiskScenarioRequest, RiskScenarioResponse]):
    """Map client assets to IPCC climate scenarios and summarize hazard exposure."""

    name = "climate.risk_scenario"
    tool_suite = "Climate Risk"
    description = (
        "Map client assets to IPCC climate scenarios and produce hazard risk exposure summaries."
    )
    priority = "Medium"
    phase = "Month 3-5"
    input_model = RiskScenarioRequest
    output_model = RiskScenarioResponse

    def __init__(self, repository: ClimateScenarioRepository | None = None) -> None:
        self._repository = repository or JsonClimateScenarioRepository()

    async def execute(
        self,
        payload: RiskScenarioRequest,
        llm: LLMProvider,
    ) -> AgentExecutionResult:
        scenarios = list(dict.fromkeys(payload.scenarios))
        horizons = list(dict.fromkeys(payload.time_horizons))
        asset_ids = {asset.asset_id for asset in payload.assets}

        scenario_context = self._repository.get_scenario_context(
            scenarios=scenarios,
            regions=[asset.region for asset in payload.assets],
        )

        user_prompt = json.dumps(
            {
                "organization_label": payload.organization_label,
                "requested_scenarios": scenarios,
                "requested_time_horizons": horizons,
                "assets": [asset.model_dump() for asset in payload.assets],
                "ipcc_reference_context": scenario_context,
            },
            indent=2,
        )

        expected_count = len(payload.assets) * len(scenarios) * len(horizons)
        max_tokens = min(8192, max(4096, expected_count * 1200))

        llm_res = await llm.generate_structured(
            system_prompt=_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            response_model=_LLMRiskScenarioResult,
            tier="standard",
            max_tokens=max_tokens,
            temperature=0.0,
        )

        warnings: list[str] = []
        valid_by_key: dict[tuple[str, str, int], AssetScenarioAssessment] = {}
        for item in llm_res.parsed.assessments:
            if item.asset_id not in asset_ids:
                warnings.append(
                    f"LLM returned unverified asset_id '{item.asset_id}'; ignored."
                )
                continue
            valid_by_key[(item.asset_id, item.scenario, item.time_horizon)] = item

        expected_keys = [
            (asset.asset_id, sc, hr)
            for asset in payload.assets
            for sc in scenarios
            for hr in horizons
        ]
        missing = [f"{a}/{s}/{h}" for a, s, h in expected_keys if (a, s, h) not in valid_by_key]
        if missing:
            raise ProviderTransientError(
                f"LLM omitted required asset-scenario combinations: {', '.join(missing)}"
            )

        ordered = [valid_by_key[key] for key in expected_keys]
        avg_score, high_severe = summarize_portfolio_risk(ordered)

        response = RiskScenarioResponse(
            scenarios_evaluated=scenarios,
            time_horizons_evaluated=horizons,
            portfolio_avg_score=avg_score,
            high_or_severe_count=high_severe,
            assessments=ordered,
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
