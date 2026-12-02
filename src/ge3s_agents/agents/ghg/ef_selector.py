"""Agent #2: Emission Factor Selector (pluggable catalog + LLM disambiguation)."""

from __future__ import annotations

import json

from pydantic import BaseModel, Field

from ge3s_agents.agents.base import AgentExecutionResult, BaseAgent
from ge3s_agents.agents.ghg.ef_catalog import (
    CandidateMatch,
    EmissionFactorRepository,
    JsonEmissionFactorRepository,
    calculate_tco2e,
    normalize_region,
    rank_candidates,
)
from ge3s_agents.agents.ghg.schemas import (
    EFSelectionRequest,
    EFSelectionResponse,
    EmissionFactorRecord,
    MatchMethod,
)
from ge3s_agents.llm.base import LLMProvider, TokenUsage

_SYSTEM_PROMPT = (
    "You are a GHG accounting specialist selecting an emission factor strictly from a verified "
    "EPA/IEA/IPCC catalog. Never invent emission factors or IDs. Choose the single best `ef_id` "
    "from the provided candidates matching fuel type, activity context, region, year, and scope. "
    "Keep the rationale concise (1-2 sentences)."
)


class _LLMEFChoice(BaseModel):
    ef_id: str = Field(description="Exact ef_id chosen from the provided candidates.")
    confidence: float = Field(ge=0.0, le=1.0)
    rationale: str = Field(min_length=5, max_length=1500)


class EmissionFactorSelectorAgent(BaseAgent[EFSelectionRequest, EFSelectionResponse]):
    """Auto-match activity data to verified EPA, IEA, or IPCC emission factors."""

    name = "ghg.emission_factor_selector"
    tool_suite = "GHG Accounting"
    description = (
        "Auto-match activity data to EPA, IEA, or IPCC emission factors by fuel, region & year."
    )
    priority = "High"
    phase = "Month 1-2"
    input_model = EFSelectionRequest
    output_model = EFSelectionResponse

    def __init__(self, repository: EmissionFactorRepository | None = None) -> None:
        self._repository = repository or JsonEmissionFactorRepository()

    async def execute(
        self,
        payload: EFSelectionRequest,
        llm: LLMProvider,
    ) -> AgentExecutionResult:
        candidates = rank_candidates(payload, self._repository)
        warnings: list[str] = []

        if candidates and self._is_unambiguous_match(candidates):
            top = candidates[0]
            method: MatchMethod = (
                "deterministic_exact" if top.exact_region else "deterministic_regional_fallback"
            )
            if not top.exact_region:
                warnings.append(
                    f"No region-specific factor for '{normalize_region(payload.region)}'; "
                    f"applied {top.record.region} factor."
                )
            if not top.exact_year:
                warnings.append(
                    f"Closest available factor year is {top.record.year} "
                    f"(requested {payload.year})."
                )
            response = self._build_response(
                payload=payload,
                factor=top.record,
                method=method,
                confidence=top.score,
                rationale=top.record.citation,
                alternatives=[c.record for c in candidates[1:4]],
                warnings=warnings,
            )
            return AgentExecutionResult(output=response.model_dump(), warnings=warnings)

        pool: list[EmissionFactorRecord] = (
            [c.record for c in candidates[:6]]
            if candidates
            else [entry.record for entry in self._repository.list_entries()]
        )
        pool_by_id = {rec.ef_id: rec for rec in pool}

        user_prompt = json.dumps(
            {
                "activity": payload.model_dump(),
                "normalized_region": normalize_region(payload.region),
                "candidates": [rec.model_dump() for rec in pool],
            },
            indent=2,
        )
        llm_res = await llm.generate_structured(
            system_prompt=_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            response_model=_LLMEFChoice,
            tier="fast",
            max_tokens=512,
            temperature=0.0,
        )

        chosen = pool_by_id.get(llm_res.parsed.ef_id)
        if chosen is None:
            chosen = pool[0]
            warnings.append(
                f"LLM returned unverified ef_id '{llm_res.parsed.ef_id}'; "
                f"reverted to verified candidate '{chosen.ef_id}'."
            )

        alts = [rec for rec in pool if rec.ef_id != chosen.ef_id][:3]
        response = self._build_response(
            payload=payload,
            factor=chosen,
            method="llm_disambiguated",
            confidence=llm_res.parsed.confidence,
            rationale=llm_res.parsed.rationale,
            alternatives=alts,
            warnings=warnings,
        )
        return AgentExecutionResult(
            output=response.model_dump(),
            usage=llm_res.usage or TokenUsage(),
            model_id=llm_res.model_id,
            provider=llm_res.provider,
            llm_calls=1,
            warnings=warnings,
        )

    @staticmethod
    def _is_unambiguous_match(candidates: list[CandidateMatch]) -> bool:
        top = candidates[0]
        if not top.exact_fuel or top.score < 0.72:
            return False
        return not (len(candidates) > 1 and (top.score - candidates[1].score) < 0.05)

    @staticmethod
    def _build_response(
        *,
        payload: EFSelectionRequest,
        factor: EmissionFactorRecord,
        method: MatchMethod,
        confidence: float,
        rationale: str,
        alternatives: list[EmissionFactorRecord],
        warnings: list[str],
    ) -> EFSelectionResponse:
        calc_tco2e: float | None = None
        norm_qty: float | None = None
        norm_unit: str | None = None

        if payload.quantity is not None:
            calc_tco2e, norm_qty, norm_unit = calculate_tco2e(
                payload.quantity, payload.unit, factor
            )
            if calc_tco2e is None:
                warnings.append(
                    f"Unit '{payload.unit}' could not be converted to factor unit '{factor.unit}'."
                )

        return EFSelectionResponse(
            matched_factor=factor,
            match_method=method,
            confidence=confidence,
            normalized_quantity=norm_qty,
            normalized_unit=norm_unit,
            calculated_tco2e=calc_tco2e,
            rationale=rationale,
            alternatives=alternatives,
        )
