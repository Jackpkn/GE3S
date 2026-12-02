"""AI credit consumption estimates across Starter, Professional, and Enterprise tiers."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from ge3s_agents.api.deps import get_store, require_api_key
from ge3s_agents.llm.pricing import (
    USD_PER_AI_CREDIT,
    AgentTokenProfile,
    TierAllocation,
    build_default_credit_estimates,
)
from ge3s_agents.orchestration.store import AgentObservedStats, RunLogStore

router = APIRouter(prefix="/credits", tags=["credits"])


class CreditEstimatesResponse(BaseModel):
    usd_per_ai_credit: float
    baseline_agent_profiles: list[AgentTokenProfile]
    tier_allocations: list[TierAllocation]
    observed_telemetry: list[AgentObservedStats]


@router.get("/estimates", response_model=CreditEstimatesResponse)
async def get_credit_estimates(
    _caller: Annotated[str, Depends(require_api_key)],
    store: Annotated[RunLogStore, Depends(get_store)],
) -> CreditEstimatesResponse:
    """Return per-agent token/credit profiles, pricing tier budgets, and live averages."""
    profiles, tiers = build_default_credit_estimates()
    observed = await store.summarize_by_agent()
    return CreditEstimatesResponse(
        usd_per_ai_credit=USD_PER_AI_CREDIT,
        baseline_agent_profiles=profiles,
        tier_allocations=tiers,
        observed_telemetry=observed,
    )
