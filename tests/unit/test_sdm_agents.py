"""Unit tests for Month 2-3 SDM Data Validation and Data Normalisation agents."""

from __future__ import annotations

from pathlib import Path

import pytest

from ge3s_agents.agents.sdm.checks import detect_findings
from ge3s_agents.agents.sdm.normalisation import DataNormalisationAgent
from ge3s_agents.agents.sdm.schemas import KPIRangeRule, NormalisationRequest, ValidationRequest
from ge3s_agents.agents.sdm.validation import DataValidationAgent
from ge3s_agents.api.container import build_default_registry
from ge3s_agents.evals.runner import EvaluationHarness
from ge3s_agents.orchestration.graph import AgentOrchestrator
from ge3s_agents.orchestration.store import SQLiteRunLogStore
from tests.fakes import FakeLLMProvider, default_mock_responder

SDM_DATASET = (
    Path(__file__).resolve().parents[2]
    / "src"
    / "ge3s_agents"
    / "evals"
    / "datasets"
    / "sdm_cases.json"
)


def _kpi(fac: str, period: str, name: str, value: float, unit: str) -> dict[str, object]:
    return {
        "facility_id": fac,
        "period": period,
        "kpi_name": name,
        "value": value,
        "unit": unit,
    }


def test_detect_findings_flags_missing_duplicate_range_unit_and_outlier() -> None:
    req = ValidationRequest(
        records=[
            _kpi("S1", "2024-01", "grid_electricity", 100, "kwh"),
            _kpi("S1", "2024-02", "grid_electricity", 105, "kwh"),
            _kpi("S1", "2024-03", "grid_electricity", 98, "kwh"),
            _kpi("S1", "2024-04", "grid_electricity", 102, "kwh"),
            _kpi("S1", "2024-05", "grid_electricity", 9900, "kwh"),
            _kpi("S1", "2024-01", "grid_electricity", 100, "kwh"),
            _kpi("S2", "", "diesel", -10, "kg"),
        ],
        range_rules=[KPIRangeRule(kpi_name="diesel", min_value=0.0, allowed_units=["litre"])],
    )
    findings = detect_findings(req)
    types = {f.issue_type for f in findings}
    expected = {
        "missing_field",
        "duplicate_entry",
        "out_of_range",
        "unit_mismatch",
        "statistical_outlier",
    }
    assert expected <= types


async def test_sdm_normalisation_converts_heterogeneous_mwh_records_to_kwh() -> None:
    agent = DataNormalisationAgent()
    llm = FakeLLMProvider(responder=default_mock_responder)
    req = NormalisationRequest(
        records=[
            {
                "Site Code": "DXB-WH-01",
                "Billing Month": "Jan 2024",
                "Utility Metric": "Grid Power",
                "Consumption": 12.5,
                "Units": "Megawatt-hours",
                "Location": "Dubai, UAE",
            }
        ]
    )

    result = await agent.execute(req, llm)
    assert result.llm_calls == 1
    first = result.output["records"][0]
    assert first["unit_converted"] is True
    assert first["conversion_factor"] == pytest.approx(1000.0)
    assert first["normalized"]["facility_id"] == "DXB-WH-01"
    assert first["normalized"]["period"] == "2024-01"
    assert first["normalized"]["kpi_name"] == "grid_electricity"
    assert first["normalized"]["value"] == pytest.approx(12500.0)
    assert first["normalized"]["unit"] == "kwh"


async def test_sdm_validation_agent_merges_findings_with_llm_remediation() -> None:
    agent = DataValidationAgent()
    llm = FakeLLMProvider(responder=default_mock_responder)
    req = ValidationRequest(
        records=[
            _kpi("S1", "2024-01", "diesel", 500, "litre"),
            _kpi("S1", "2024-01", "diesel", 500, "litre"),
        ]
    )
    result = await agent.execute(req, llm)
    assert result.llm_calls == 1
    assert result.output["ready_for_reporting"] is False
    assert result.output["flagged_records"] == 1
    assert result.output["issues"][0]["issue_type"] == "duplicate_entry"
    assert result.warnings == []


async def test_sdm_eval_dataset_passes_harness() -> None:
    orchestrator = AgentOrchestrator(
        registry=build_default_registry(),
        llm=FakeLLMProvider(responder=default_mock_responder),
        store=SQLiteRunLogStore(":memory:"),
    )
    harness = EvaluationHarness(orchestrator)
    summary = await harness.run_dataset(SDM_DATASET)

    assert summary.total_cases == 3
    assert summary.passed_cases == 3
    assert summary.accuracy_rate == 1.0
    assert summary.hallucination_rate == 0.0
