"""AI credit consumption estimates across Starter, Professional, and Enterprise tiers."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from ge3s_agents.api.container import AppContainer
from ge3s_agents.api.deps import get_container, get_store, require_api_key
from ge3s_agents.llm.pricing import (
    AgentTokenProfile,
    TierAllocation,
    build_credit_estimates,
)
from ge3s_agents.orchestration.store import AgentObservedStats, RunLogStore

router = APIRouter(prefix="/credits", tags=["credits"])


class CreditEstimatesResponse(BaseModel):
    usd_per_ai_credit: float
    agent_profiles: list[AgentTokenProfile]
    tier_allocations: list[TierAllocation]
    observed_telemetry: list[AgentObservedStats]


@router.get("/estimates", response_model=CreditEstimatesResponse)
async def get_credit_estimates(
    _caller: Annotated[str, Depends(require_api_key)],
    container: Annotated[AppContainer, Depends(get_container)],
    store: Annotated[RunLogStore, Depends(get_store)],
) -> CreditEstimatesResponse:
    """Return config-driven + live-blended token/credit profiles and tier budgets."""
    observed = await store.summarize_by_agent()
    usd_per_credit, profiles, tiers = build_credit_estimates(
        observed_stats=observed,
        config_path=container.settings.ge3s_pricing_config_path,
    )
    return CreditEstimatesResponse(
        usd_per_ai_credit=usd_per_credit,
        agent_profiles=profiles,
        tier_allocations=tiers,
        observed_telemetry=observed,
    )
