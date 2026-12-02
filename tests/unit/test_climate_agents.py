"""Unit tests for Month 3-5 Climate Risk Scenario and Regulatory Radar agents."""

from __future__ import annotations

from pathlib import Path

import pytest

from ge3s_agents.agents.climate.regulatory_radar import RegulatoryRadarAgent
from ge3s_agents.agents.climate.repositories import summarize_portfolio_risk
from ge3s_agents.agents.climate.risk_scenario import RiskScenarioAgent
from ge3s_agents.agents.climate.schemas import (
    AssetScenarioAssessment,
    ClientAsset,
    ClientRegulatoryProfile,
    HazardExposure,
    RegulatoryFeedItem,
    RegulatoryRadarRequest,
    RiskScenarioRequest,
)
from ge3s_agents.api.container import build_default_registry
from ge3s_agents.core.exceptions import ProviderTransientError
from ge3s_agents.evals.runner import EvaluationHarness
from ge3s_agents.orchestration.graph import AgentOrchestrator
from ge3s_agents.orchestration.store import SQLiteRunLogStore
from tests.fakes import FakeLLMProvider, default_mock_responder

CLIMATE_DATASET = (
    Path(__file__).resolve().parents[2]
    / "src"
    / "ge3s_agents"
    / "evals"
    / "datasets"
    / "climate_cases.json"
)


def test_summarize_portfolio_risk_computes_exact_rollups() -> None:
    hazard = HazardExposure(
        hazard="extreme_heat",
        risk_level="high",
        exposure_score=75.0,
        impact_summary="Heat load.",
        adaptation_measure="Upgrade cooling.",
    )
    items = [
        AssetScenarioAssessment(
            asset_id="A1",
            scenario="SSP2-4.5",
            time_horizon=2050,
            overall_risk_level="moderate",
            overall_score=50.0,
            hazard_exposures=[hazard],
        ),
        AssetScenarioAssessment(
            asset_id="A2",
            scenario="SSP5-8.5",
            time_horizon=2050,
            overall_risk_level="severe",
            overall_score=90.0,
            hazard_exposures=[hazard],
        ),
    ]
    avg, high_severe = summarize_portfolio_risk(items)
    assert avg == pytest.approx(70.0)
    assert high_severe == 1


async def test_risk_scenario_guards_hallucinated_and_missing_assets() -> None:
    agent = RiskScenarioAgent()
    req = RiskScenarioRequest(
        scenarios=["SSP2-4.5"],
        time_horizons=[2050],
        assets=[ClientAsset(asset_id="UAE-WH-1", asset_type="warehouse", region="UAE")],
    )
    llm_missing = FakeLLMProvider(
        responses=[
            {
                "assessments": [
                    {
                        "asset_id": "FAKE-ASSET",
                        "scenario": "SSP2-4.5",
                        "time_horizon": 2050,
                        "overall_risk_level": "high",
                        "overall_score": 70.0,
                        "hazard_exposures": [
                            {
                                "hazard": "extreme_heat",
                                "risk_level": "high",
                                "exposure_score": 70.0,
                                "impact_summary": "Heat stress.",
                                "adaptation_measure": "Add shading.",
                            }
                        ],
                    }
                ],
                "executive_summary": "Invalid asset assessment.",
            }
        ]
    )
    with pytest.raises(ProviderTransientError, match="omitted required asset-scenario"):
        await agent.execute(req, llm_missing)


async def test_regulatory_radar_merges_live_extra_feed_items() -> None:
    agent = RegulatoryRadarAgent()
    llm = FakeLLMProvider(responder=default_mock_responder)
    live_feed = RegulatoryFeedItem(
        regulation_id="UAE-MRV-2026-UPDATE",
        name="UAE MRV Implementing Rules Update",
        jurisdiction="UAE",
        effective_date="2026-06-01",
        status="in_force",
        covered_sectors=["logistics"],
        covered_regions=["UAE"],
        key_obligations=["Quarterly Scope 1/2 reporting"],
    )
    req = RegulatoryRadarRequest(
        client_profile=ClientRegulatoryProfile(
            operating_regions=["UAE"],
            industry_sector="Logistics",
        ),
        jurisdictions=["UAE"],
        extra_feed_items=[live_feed],
    )
    res = await agent.execute(req, llm)
    reg_ids = {e["regulation_id"] for e in res.output["exposures"]}
    assert "UAE-MRV-2026-UPDATE" in reg_ids
    assert "UAE-GHG-LAW-2024" in reg_ids
    assert res.output["flagged_exposure_count"] >= 2


async def test_climate_eval_dataset_passes_harness() -> None:
    orchestrator = AgentOrchestrator(
        registry=build_default_registry(),
        llm=FakeLLMProvider(responder=default_mock_responder),
        store=SQLiteRunLogStore(":memory:"),
    )
    harness = EvaluationHarness(orchestrator)
    summary = await harness.run_dataset(CLIMATE_DATASET)

    assert summary.total_cases == 2
    assert summary.passed_cases == 2
    assert summary.accuracy_rate == 1.0
    assert summary.hallucination_rate == 0.0
