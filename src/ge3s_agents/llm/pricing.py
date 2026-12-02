"""Config-driven token cost estimation and live-blended GE3S AI credit projections."""

from __future__ import annotations

import json
from collections.abc import Sequence
from functools import lru_cache
from pathlib import Path
from typing import Literal, Protocol

from pydantic import BaseModel, Field

from ge3s_agents.llm.base import TokenUsage

_DEFAULT_PRICING_PATH = Path(__file__).parent / "data" / "pricing_config.json"


class ModelRateConfig(BaseModel):
    pattern: str = ""
    input_per_million: float = Field(ge=0.0)
    output_per_million: float = Field(ge=0.0)


class BaselineAgentConfig(BaseModel):
    agent_name: str
    tool_suite: str
    recommended_model: str
    avg_input_tokens: int = Field(ge=0)
    avg_output_tokens: int = Field(ge=0)


class PricingConfig(BaseModel):
    usd_per_ai_credit: float = Field(gt=0.0)
    buffer_multiplier: float = Field(ge=1.0)
    default_model_rate: ModelRateConfig
    model_rates: list[ModelRateConfig]
    baseline_agent_profiles: list[BaselineAgentConfig]
    tier_monthly_volumes: dict[str, dict[str, int]]


class ObservedStatsLike(Protocol):
    agent_name: str
    run_count: int
    avg_input_tokens: float
    avg_output_tokens: float
    avg_cost_usd: float
    avg_ai_credits: float


class AgentTokenProfile(BaseModel):
    """Per-agent token and credit footprint (live observed or config baseline)."""

    agent_name: str
    tool_suite: str
    recommended_model: str
    source: Literal["observed", "baseline"] = "baseline"
    observed_runs: int = Field(default=0, ge=0)
    avg_input_tokens: float = Field(ge=0.0)
    avg_output_tokens: float = Field(ge=0.0)
    est_cost_usd: float = Field(ge=0.0)
    est_credits_per_run: float = Field(ge=0.0)


class TierAllocation(BaseModel):
    """Projected monthly credit allocation for a GE3S pricing tier."""

    tier: str
    monthly_runs_by_agent: dict[str, int]
    total_monthly_credits: float
    recommended_credit_allowance: int
    est_monthly_llm_cost_usd: float


@lru_cache(maxsize=4)
def load_pricing_config(config_path: str | None = None) -> PricingConfig:
    """Load pricing rates and tier volumes from external JSON config."""
    path = Path(config_path) if config_path else _DEFAULT_PRICING_PATH
    return PricingConfig.model_validate(json.loads(path.read_text(encoding="utf-8")))


def lookup_model_rate(model_id: str, config_path: str | None = None) -> ModelRateConfig:
    """Resolve USD/1M token rate from configured rate patterns."""
    cfg = load_pricing_config(config_path)
    lowered = model_id.lower()
    for rate in cfg.model_rates:
        if rate.pattern.lower() in lowered:
            return rate
    return cfg.default_model_rate


def estimate_cost_usd(
    model_id: str,
    usage: TokenUsage,
    *,
    config_path: str | None = None,
) -> float:
    """Calculate estimated inference cost in USD including prompt-cache read/write multipliers."""
    rate = lookup_model_rate(model_id, config_path)
    input_cost = (usage.input_tokens / 1_000_000) * rate.input_per_million
    cache_read_cost = (usage.cache_read_tokens / 1_000_000) * (rate.input_per_million * 0.1)
    cache_write_cost = (usage.cache_write_tokens / 1_000_000) * (rate.input_per_million * 1.25)
    output_cost = (usage.output_tokens / 1_000_000) * rate.output_per_million
    return round(input_cost + cache_read_cost + cache_write_cost + output_cost, 6)


def estimate_ai_credits(cost_usd: float, *, config_path: str | None = None) -> float:
    """Convert USD inference cost into GE3S AI credit units."""
    cfg = load_pricing_config(config_path)
    return round(cost_usd / cfg.usd_per_ai_credit, 4)


def build_credit_estimates(
    *,
    observed_stats: Sequence[ObservedStatsLike] = (),
    config_path: str | None = None,
) -> tuple[float, list[AgentTokenProfile], list[TierAllocation]]:
    """Build per-agent and tier credit projections blending live observed averages."""
    cfg = load_pricing_config(config_path)
    observed_by_agent = {s.agent_name: s for s in observed_stats if s.run_count > 0}

    profiles: list[AgentTokenProfile] = []
    unit_map: dict[str, tuple[float, float]] = {}

    for base in cfg.baseline_agent_profiles:
        obs = observed_by_agent.get(base.agent_name)
        if obs is not None:
            cost = obs.avg_cost_usd
            credits = obs.avg_ai_credits
            profile = AgentTokenProfile(
                agent_name=base.agent_name,
                tool_suite=base.tool_suite,
                recommended_model=base.recommended_model,
                source="observed",
                observed_runs=obs.run_count,
                avg_input_tokens=obs.avg_input_tokens,
                avg_output_tokens=obs.avg_output_tokens,
                est_cost_usd=cost,
                est_credits_per_run=credits,
            )
        else:
            usage = TokenUsage(
                input_tokens=base.avg_input_tokens,
                output_tokens=base.avg_output_tokens,
            )
            cost = estimate_cost_usd(base.recommended_model, usage, config_path=config_path)
            credits = estimate_ai_credits(cost, config_path=config_path)
            profile = AgentTokenProfile(
                agent_name=base.agent_name,
                tool_suite=base.tool_suite,
                recommended_model=base.recommended_model,
                source="baseline",
                observed_runs=0,
                avg_input_tokens=float(base.avg_input_tokens),
                avg_output_tokens=float(base.avg_output_tokens),
                est_cost_usd=cost,
                est_credits_per_run=credits,
            )
        profiles.append(profile)
        unit_map[base.agent_name] = (credits, cost)

    tiers: list[TierAllocation] = []
    for tier_name, volumes in cfg.tier_monthly_volumes.items():
        total_credits = sum(unit_map[k][0] * n for k, n in volumes.items() if k in unit_map)
        total_cost = sum(unit_map[k][1] * n for k, n in volumes.items() if k in unit_map)
        buffered = int(round(total_credits * cfg.buffer_multiplier, -2)) or 500
        tiers.append(
            TierAllocation(
                tier=tier_name,
                monthly_runs_by_agent=volumes,
                total_monthly_credits=round(total_credits, 2),
                recommended_credit_allowance=buffered,
                est_monthly_llm_cost_usd=round(total_cost, 2),
            )
        )

    return cfg.usd_per_ai_credit, profiles, tiers
