"""Agent #10: Sustainable Materials Substitution Recommender."""

from __future__ import annotations

import json

from pydantic import BaseModel, Field

from ge3s_agents.agents.base import AgentExecutionResult, BaseAgent
from ge3s_agents.agents.materials.catalog import (
    JsonMaterialCatalogRepository,
    MaterialCatalogRepository,
    calculate_substitution_impact,
)
from ge3s_agents.agents.materials.schemas import (
    MaterialAlternativeRecord,
    MaterialRecommendation,
    SubstitutionRequest,
    SubstitutionResponse,
)
from ge3s_agents.core.exceptions import ProviderTransientError
from ge3s_agents.llm.base import LLMProvider

_SYSTEM_PROMPT = (
    "You are a sustainable materials and life-cycle assessment (LCA) specialist recommending "
    "lower-carbon or responsibly sourced material substitutions for GE3S Sustainable Materials. "
    "OUTPUT CONTRACT: Select and rank up to `top_k` alternatives strictly from the provided "
    "`catalog_candidates`, preserving each `material_id` verbatim. Never invent material IDs or "
    "carbon factors. Prioritize alternatives matching the client's `spend_category`, `region`, "
    "`max_cost_premium_pct`, and `required_certifications`, providing a concise "
    "`adoption_rationale`, practical `implementation_steps`, and a brief `executive_summary`."
)


class _LLMMaterialPick(BaseModel):
    material_id: str = Field(description="Exact material_id from catalog_candidates.")
    adoption_rationale: str = Field(min_length=5, max_length=1000)
    implementation_steps: list[str] = Field(min_length=1, max_length=6)


class _LLMSubstitutionPlan(BaseModel):
    picks: list[_LLMMaterialPick] = Field(min_length=1)
    executive_summary: str = Field(min_length=10, max_length=2000)


class SubstitutionRecommenderAgent(BaseAgent[SubstitutionRequest, SubstitutionResponse]):
    """Suggest lower-carbon or responsibly sourced material alternatives by spend category."""

    name = "materials.substitution_recommender"
    tool_suite = "Sustainable Materials"
    description = (
        "Recommend lower-carbon and responsibly sourced material alternatives by spend category "
        "with deterministic CO2e savings and cost impact estimates."
    )
    priority = "Low"
    phase = "Month 6-8"
    input_model = SubstitutionRequest
    output_model = SubstitutionResponse

    def __init__(self, repository: MaterialCatalogRepository | None = None) -> None:
        self._repository = repository or JsonMaterialCatalogRepository()

    async def execute(
        self,
        payload: SubstitutionRequest,
        llm: LLMProvider,
    ) -> AgentExecutionResult:
        candidates: list[MaterialAlternativeRecord] = self._repository.list_by_category(
            payload.spend_category
        )
        if not candidates:
            candidates = list(self._repository.list_all())

        by_id = {c.material_id: c for c in candidates}
        user_prompt = json.dumps(
            {
                "request": payload.model_dump(),
                "catalog_candidates": [c.model_dump() for c in candidates],
            },
            indent=2,
        )

        llm_res = await llm.generate_structured(
            system_prompt=_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            response_model=_LLMSubstitutionPlan,
            tier="fast",
            max_tokens=2560,
            temperature=0.0,
        )

        warnings: list[str] = []
        recommendations: list[MaterialRecommendation] = []
        seen: set[str] = set()

        for pick in llm_res.parsed.picks:
            if pick.material_id not in by_id:
                warnings.append(
                    f"LLM returned unverified material_id '{pick.material_id}'; ignored."
                )
                continue
            if pick.material_id in seen or len(recommendations) >= payload.top_k:
                continue
            seen.add(pick.material_id)

            mat = by_id[pick.material_id]
            red_pct, tco2e_saved, cost_usd = calculate_substitution_impact(
                mat,
                annual_mass_tonnes=payload.annual_mass_tonnes,
                annual_spend_usd=payload.annual_spend_usd,
            )
            recommendations.append(
                MaterialRecommendation(
                    rank=len(recommendations) + 1,
                    material_id=mat.material_id,
                    alternative_name=mat.alternative_name,
                    baseline_kg_co2e_per_kg=mat.baseline_kg_co2e_per_kg,
                    alternative_kg_co2e_per_kg=mat.alternative_kg_co2e_per_kg,
                    co2e_reduction_pct=red_pct,
                    estimated_annual_tco2e_saved=tco2e_saved,
                    estimated_cost_delta_pct_range=(mat.cost_delta_pct_min, mat.cost_delta_pct_max),
                    estimated_annual_cost_impact_usd_range=cost_usd,
                    certifications=mat.certifications,
                    adoption_rationale=pick.adoption_rationale,
                    implementation_steps=pick.implementation_steps,
                )
            )

        if not recommendations:
            raise ProviderTransientError(
                "LLM returned no verified material_id recommendations from catalog."
            )

        response = SubstitutionResponse(
            spend_category=payload.spend_category,
            current_material=payload.current_material,
            recommendations=recommendations,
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
