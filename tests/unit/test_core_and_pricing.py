"""Unit tests for API key verification, PII scrubbing, and AI credit pricing."""

from __future__ import annotations

import pytest

from ge3s_agents.core.exceptions import AuthenticationError
from ge3s_agents.core.security import scrub_pii, verify_api_key
from ge3s_agents.llm.base import TokenUsage
from ge3s_agents.llm.pricing import (
    build_default_credit_estimates,
    estimate_ai_credits,
    estimate_cost_usd,
)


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


def test_credit_pricing_and_tier_allocations() -> None:
    usage = TokenUsage(input_tokens=1000, output_tokens=500)
    cost = estimate_cost_usd("claude-sonnet-4-6", usage)
    assert cost == pytest.approx(0.0105, rel=1e-4)
    assert estimate_ai_credits(cost) == pytest.approx(10.5, rel=1e-4)

    profiles, tiers = build_default_credit_estimates()
    assert len(profiles) >= 5
    tier_names = [t.tier for t in tiers]
    assert tier_names == ["Starter", "Professional", "Enterprise"]
    assert tiers[0].recommended_credit_allowance < tiers[1].recommended_credit_allowance
    assert tiers[1].recommended_credit_allowance < tiers[2].recommended_credit_allowance
