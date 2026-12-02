"""Unit tests for API key verification, PII scrubbing, and AI credit pricing."""

from __future__ import annotations

import pytest

from ge3s_agents.core.config import Settings
from ge3s_agents.core.exceptions import AuthenticationError
from ge3s_agents.core.security import scrub_pii, verify_api_key
from ge3s_agents.llm.base import TokenUsage
from ge3s_agents.llm.pricing import (
    build_credit_estimates,
    estimate_ai_credits,
    estimate_cost_usd,
)
from ge3s_agents.orchestration.store import AgentObservedStats


def test_verify_api_key_accepts_valid_and_returns_fingerprint() -> None:
    fp = verify_api_key("valid-key-123", ["other-key", "valid-key-123"])
    assert fp.startswith("key_")
    assert "valid-key" not in fp


def test_verify_api_key_rejects_missing_or_invalid() -> None:
    with pytest.raises(AuthenticationError):
        verify_api_key(None, ["valid-key"])
    with pytest.raises(AuthenticationError):
        verify_api_key("wrong-key", ["valid-key"])


def test_scrub_pii_redacts_sensitive_fields_without_corrupting_ghg_numbers() -> None:
    payload = {
        "organization_label": "Facility A",
        "contact_name": "Jane Doe",
        "notes": "Report from ops@client.ae (+971 50 123 4567), ID 784-1990-1234567-1",
        "reporting_year": 2024,
        "scope_1_tco2e": 12450.75,
        "period": "2024-01-15",
    }
    cleaned, count = scrub_pii(payload)
    assert count == 4
    assert cleaned["contact_name"] == "[REDACTED_PII]"
    assert "[REDACTED_EMAIL]" in cleaned["notes"]
    assert "[REDACTED_PHONE]" in cleaned["notes"]
    assert "[REDACTED_ID]" in cleaned["notes"]
    assert cleaned["reporting_year"] == 2024
    assert cleaned["scope_1_tco2e"] == 12450.75
    assert cleaned["period"] == "2024-01-15"


def test_production_settings_reject_default_dev_api_key() -> None:
    with pytest.raises(ValueError, match="GE3S_API_KEYS"):
        Settings(ge3s_environment="production", ge3s_api_keys="dev-ge3s-local-key")

    cfg = Settings(ge3s_environment="production", ge3s_api_keys="prod-key-abc123")
    assert cfg.parsed_api_keys == ["prod-key-abc123"]


def test_credit_pricing_and_live_observed_blending() -> None:
    usage = TokenUsage(input_tokens=1000, output_tokens=500)
    cost = estimate_cost_usd("claude-sonnet-4-6", usage)
    assert cost == pytest.approx(0.0105, rel=1e-4)
    assert estimate_ai_credits(cost) == pytest.approx(10.5, rel=1e-4)

    observed = [
        AgentObservedStats(
            agent_name="ghg.report_narrative",
            run_count=4,
            avg_input_tokens=1500.0,
            avg_output_tokens=600.0,
            avg_cost_usd=0.0135,
            avg_ai_credits=13.5,
            avg_latency_ms=1450.0,
        )
    ]
    usd_per_credit, profiles, tiers = build_credit_estimates(observed_stats=observed)
    assert usd_per_credit == 0.001
    narrative_profile = next(p for p in profiles if p.agent_name == "ghg.report_narrative")
    assert narrative_profile.source == "observed"
    assert narrative_profile.observed_runs == 4
    assert narrative_profile.est_credits_per_run == 13.5

    tier_names = [t.tier for t in tiers]
    assert tier_names == ["Starter", "Professional", "Enterprise"]
    assert tiers[0].recommended_credit_allowance < tiers[1].recommended_credit_allowance
    assert tiers[1].recommended_credit_allowance < tiers[2].recommended_credit_allowance
