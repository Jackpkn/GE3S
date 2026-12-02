"""Per-model token cost estimation and GE3S AI credit tier projections."""

from __future__ import annotations

from dataclasses import dataclass

from pydantic import BaseModel, Field

from ge3s_agents.llm.base import TokenUsage


@dataclass(frozen=True, slots=True)
class ModelRate:
    """USD per 1M input and output tokens."""

    input_per_million: float
    output_per_million: float


# Reference rates (USD / 1M tokens) matched by model-id substring.
_MODEL_RATES: tuple[tuple[str, ModelRate], ...] = (
    ("claude-opus-4", ModelRate(input_per_million=15.0, output_per_million=75.0)),
    ("claude-sonnet-4", ModelRate(input_per_million=3.0, output_per_million=15.0)),
    ("claude-haiku-4", ModelRate(input_per_million=0.80, output_per_million=4.0)),
    ("gpt-oss-120b", ModelRate(input_per_million=0.15, output_per_million=0.60)),
    ("nova-pro", ModelRate(input_per_million=0.80, output_per_million=3.20)),
    ("nova-lite", ModelRate(input_per_million=0.06, output_per_million=0.24)),
)
_DEFAULT_RATE = ModelRate(input_per_million=3.0, output_per_million=15.0)
USD_PER_AI_CREDIT = 0.001  # 1 GE3S AI credit = $0.001 raw inference cost


def lookup_model_rate(model_id: str) -> ModelRate:
    """Resolve USD/1M token rate from a provider model identifier."""
    lowered = model_id.lower()
    for pattern, rate in _MODEL_RATES:
        if pattern in lowered:
            return rate
    return _DEFAULT_RATE


def estimate_cost_usd(model_id: str, usage: TokenUsage) -> float:
    """Calculate estimated inference cost in USD."""
    rate = lookup_model_rate(model_id)
    input_cost = (usage.input_tokens / 1_000_000) * rate.input_per_million
    output_cost = (usage.output_tokens / 1_000_000) * rate.output_per_million
    return round(input_cost + output_cost, 6)


def estimate_ai_credits(cost_usd: float) -> float:
    """Convert USD inference cost into GE3S AI credit units."""
    return round(cost_usd / USD_PER_AI_CREDIT, 4)


class AgentTokenProfile(BaseModel):
    """Per-agent expected token and credit footprint for one invocation."""

    agent_name: str
    tool_suite: str
    recommended_model: str
    avg_input_tokens: int = Field(ge=0)
    avg_output_tokens: int = Field(ge=0)
    est_cost_usd: float = Field(ge=0.0)
    est_credits_per_run: float = Field(ge=0.0)


class TierAllocation(BaseModel):
    """Projected monthly credit allocation for a GE3S pricing tier."""

    tier: str
    monthly_runs_by_agent: dict[str, int]
    total_monthly_credits: float
    recommended_credit_allowance: int
    est_monthly_llm_cost_usd: float


def build_default_credit_estimates() -> tuple[list[AgentTokenProfile], list[TierAllocation]]:
    """Produce baseline per-agent and Starter/Professional/Enterprise projections."""
    raw_profiles = [
        ("ghg.emission_factor_selector", "GHG Accounting", "claude-haiku-4-5-20251001", 650, 220),
        ("ghg.report_narrative", "GHG Accounting", "claude-sonnet-4-6", 2400, 1100),
        ("sdm.data_validation", "SDM", "claude-haiku-4-5-20251001", 900, 350),
        ("sdm.data_normalisation", "SDM", "claude-haiku-4-5-20251001", 800, 300),
        ("esg.gap_analysis", "ESG Rating", "claude-sonnet-4-6", 3500, 1400),
    ]

    profiles: list[AgentTokenProfile] = []
    credits_map: dict[str, tuple[float, float]] = {}
    for name, tool, model, in_tok, out_tok in raw_profiles:
        cost = estimate_cost_usd(model, TokenUsage(input_tokens=in_tok, output_tokens=out_tok))
        credits = estimate_ai_credits(cost)
        credits_map[name] = (credits, cost)
        profiles.append(
            AgentTokenProfile(
                agent_name=name,
                tool_suite=tool,
                recommended_model=model,
                avg_input_tokens=in_tok,
                avg_output_tokens=out_tok,
                est_cost_usd=cost,
                est_credits_per_run=credits,
            )
        )

    tier_volumes = {
        "Starter": {
            "ghg.emission_factor_selector": 250,
            "ghg.report_narrative": 10,
            "sdm.data_validation": 100,
            "sdm.data_normalisation": 100,
            "esg.gap_analysis": 5,
        },
        "Professional": {
            "ghg.emission_factor_selector": 1500,
            "ghg.report_narrative": 60,
            "sdm.data_validation": 600,
            "sdm.data_normalisation": 600,
            "esg.gap_analysis": 30,
        },
        "Enterprise": {
            "ghg.emission_factor_selector": 10000,
            "ghg.report_narrative": 300,
            "sdm.data_validation": 4000,
            "sdm.data_normalisation": 4000,
            "esg.gap_analysis": 150,
        },
    }

    tiers: list[TierAllocation] = []
    for tier_name, volumes in tier_volumes.items():
        total_credits = sum(credits_map[k][0] * count for k, count in volumes.items())
        total_cost = sum(credits_map[k][1] * count for k, count in volumes.items())
        buffered = int(round(total_credits * 1.25, -2)) or 500
        tiers.append(
            TierAllocation(
                tier=tier_name,
                monthly_runs_by_agent=volumes,
                total_monthly_credits=round(total_credits, 2),
                recommended_credit_allowance=buffered,
                est_monthly_llm_cost_usd=round(total_cost, 2),
            )
        )

    return profiles, tiers
