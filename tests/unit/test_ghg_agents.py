"""Unit tests for GHG Accounting agents and deterministic catalog/grounding logic."""

from __future__ import annotations

import pytest

from ge3s_agents.agents.ghg.ef_selector import EmissionFactorSelectorAgent
from ge3s_agents.agents.ghg.report_narrative import ReportNarrativeAgent
from ge3s_agents.agents.ghg.schemas import EFSelectionRequest, ReportNarrativeRequest
from tests.fakes import FakeLLMProvider, default_mock_responder


async def test_ef_selector_matches_uae_electricity_deterministically_with_zero_llm_calls() -> None:
    agent = EmissionFactorSelectorAgent()
    llm = FakeLLMProvider()
    req = EFSelectionRequest(
        activity_description="Warehouse purchased electricity in Dubai",
        fuel_type="grid_electricity",
        region="Dubai",
        year=2024,
        quantity=120.0,
        unit="MWh",
        preferred_source="IEA",
        scope_hint="Scope 2",
    )

    result = await agent.execute(req, llm)
    assert result.llm_calls == 0
    assert len(llm.calls) == 0
    assert result.output["matched_factor"]["ef_id"] == "IEA-2024-ELEC-UAE"
    assert result.output["match_method"] == "deterministic_exact"
    assert result.output["normalized_quantity"] == 120000.0
    assert result.output["calculated_tco2e"] == pytest.approx(48.48, rel=1e-4)


async def test_ef_selector_uses_llm_for_ambiguous_description_and_guards_unverified_ids() -> None:
    agent = EmissionFactorSelectorAgent()
    hallucinating_llm = FakeLLMProvider(
        responses=[
            {
                "ef_id": "FAKE-9999-HALLUCINATED",
                "confidence": 0.99,
                "rationale": "Invented factor ID.",
            }
        ]
    )
    req = EFSelectionRequest(
        activity_description="Top-up of central chiller cooling gas",
        fuel_type="cooling_gas_blend",
        region="UAE",
        year=2024,
        quantity=2.0,
        unit="kg",
    )

    result = await agent.execute(req, hallucinating_llm)
    assert result.llm_calls == 1
    assert result.output["matched_factor"]["ef_id"] != "FAKE-9999-HALLUCINATED"
    assert any("unverified ef_id" in w.lower() for w in result.warnings)


async def test_report_narrative_passes_numeric_grounding_for_verified_commentary() -> None:
    agent = ReportNarrativeAgent()
    llm = FakeLLMProvider(responder=default_mock_responder)
    req = ReportNarrativeRequest(
        organization_label="Client Logistics Group A",
        reporting_year=2024,
        scope_1_tco2e=420.5,
        scope_2_tco2e=310.0,
        scope_3_tco2e=269.5,
        prior_year_total_tco2e=1100.0,
        target_reduction_pct=15.0,
        sections=["executive_summary", "scope_1_analysis", "scope_2_analysis"],
        breakdowns=[
            {
                "category": "Mobile Fleet Diesel",
                "scope": "Scope 1",
                "tco2e": 350.0,
                "yoy_change_pct": -6.5,
            },
            {
                "category": "Warehouse Grid Electricity",
                "scope": "Scope 2",
                "tco2e": 310.0,
                "yoy_change_pct": -11.2,
            },
        ],
    )

    result = await agent.execute(req, llm)
    assert result.llm_calls == 1
    assert result.output["total_tco2e"] == 1000.0
    assert result.output["yoy_change_pct"] == -9.09
    assert result.output["grounding_verified"] is True
    assert result.output["ungrounded_numbers"] == []
    assert result.warnings == []


async def test_report_narrative_flags_hallucinated_numbers() -> None:
    agent = ReportNarrativeAgent()
    bad_llm = FakeLLMProvider(
        responses=[
            {
                "sections": [
                    {
                        "section_id": "executive_summary",
                        "title": "Executive Summary",
                        "commentary": (
                            "Total 2024 emissions were 1,000 tCO2e, saving $845,000 and cutting "
                            "intensity by 47.3% versus peers."
                        ),
                        "cited_figures": ["1,000 tCO2e"],
                    }
                ]
            }
        ]
    )
    req = ReportNarrativeRequest(
        reporting_year=2024,
        scope_1_tco2e=600.0,
        scope_2_tco2e=400.0,
        sections=["executive_summary"],
    )

    result = await agent.execute(req, bad_llm)
    assert result.output["grounding_verified"] is False
    assert "845,000" in result.output["ungrounded_numbers"]
    assert "47.3%" in result.output["ungrounded_numbers"]
    assert len(result.warnings) == 1
