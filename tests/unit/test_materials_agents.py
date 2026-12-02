"""Unit tests for Month 5-8 Sustainable Materials agents (#9 and #10)."""

from __future__ import annotations

from pathlib import Path

import pytest

from ge3s_agents.agents.materials.catalog import (
    JsonMaterialCatalogRepository,
    calculate_substitution_impact,
)
from ge3s_agents.agents.materials.schemas import (
    ScreeningCriteria,
    SubstitutionRequest,
    SupplierRecord,
    SupplierScreeningRequest,
)
from ge3s_agents.agents.materials.screening_rules import evaluate_supplier_rules
from ge3s_agents.agents.materials.substitution_recommender import SubstitutionRecommenderAgent
from ge3s_agents.agents.materials.supplier_screening import SupplierScreeningAgent
from ge3s_agents.api.container import build_default_registry
from ge3s_agents.evals.runner import EvaluationHarness
from ge3s_agents.orchestration.graph import AgentOrchestrator
from ge3s_agents.orchestration.store import SQLiteRunLogStore
from tests.fakes import FakeLLMProvider, default_mock_responder

MATERIALS_DATASET = (
    Path(__file__).resolve().parents[2]
    / "src"
    / "ge3s_agents"
    / "evals"
    / "datasets"
    / "materials_cases.json"
)


def test_deterministic_supplier_rules_flag_sanctioned_and_high_intensity_suppliers() -> None:
    criteria = ScreeningCriteria(required_certifications=["ISO 14001"])
    risky = SupplierRecord(
        supplier_id="SUP-1",
        supplier_label="Risky Smelter",
        country="IN",
        spend_category="structural_steel",
        certifications=[],
        emissions_intensity_kg_co2e_per_usd=2.8,
        regulatory_sanctions=["Fine 2024"],
    )
    pre = evaluate_supplier_rules(risky, criteria)
    assert pre.must_flag_for_review is True
    assert pre.baseline_risk_floor >= 80.0
    assert any("regulatory_sanctions" in t for t in pre.triggers)


def test_deterministic_substitution_impact_math() -> None:
    repo = JsonMaterialCatalogRepository()
    steel_eaf = next(m for m in repo.list_all() if m.material_id == "MAT-STEEL-EAF-REC")
    red_pct, saved_tco2e, cost_range = calculate_substitution_impact(
        steel_eaf,
        annual_mass_tonnes=1000.0,
        annual_spend_usd=1_000_000.0,
    )
    assert red_pct == pytest.approx(72.38, rel=1e-3)
    assert saved_tco2e == pytest.approx(1520.0, rel=1e-4)
    assert cost_range == (0.0, 60000.0)


async def test_supplier_screening_enforces_deterministic_risk_floor() -> None:
    agent = SupplierScreeningAgent()
    # Even if LLM tries to downgrade a sanctioned supplier to low/unflagged, floor holds!
    soft_llm = FakeLLMProvider(
        responses=[
            {
                "results": [
                    {
                        "supplier_id": "SUP-SANC",
                        "risk_tier": "low",
                        "risk_score": 15.0,
                        "flag_for_review": False,
                        "additional_triggers": [],
                        "rationale": "Looks okay.",
                        "due_diligence_actions": ["Monitor."],
                    }
                ],
                "executive_summary": "Screened supplier.",
            }
        ]
    )
    req = SupplierScreeningRequest(
        suppliers=[
            SupplierRecord(
                supplier_id="SUP-SANC",
                supplier_label="Sanctioned Vendor",
                country="EU",
                spend_category="timber_and_wood",
                deforestation_or_forced_labor_alert=True,
                regulatory_sanctions=["EUDR violation"],
            )
        ]
    )
    res = await agent.execute(req, soft_llm)
    verdict = res.output["results"][0]
    assert verdict["flag_for_review"] is True
    assert verdict["risk_tier"] == "critical"
    assert verdict["risk_score"] >= 80.0


async def test_substitution_recommender_drops_hallucinated_material_ids() -> None:
    agent = SubstitutionRecommenderAgent()
    llm = FakeLLMProvider(
        responses=[
            {
                "picks": [
                    {
                        "material_id": "MAT-FAKE-999",
                        "adoption_rationale": "Invented material.",
                        "implementation_steps": ["None."],
                    },
                    {
                        "material_id": "MAT-STEEL-EAF-REC",
                        "adoption_rationale": "Scrap-based EAF steel cuts Scope 3 steel emissions.",
                        "implementation_steps": ["Verify ResponsibleSteel EPD."],
                    },
                ],
                "executive_summary": "Recommended EAF recycled steel.",
            }
        ]
    )
    res = await agent.execute(
        SubstitutionRequest(
            spend_category="structural_steel",
            current_material="Primary Steel",
            annual_mass_tonnes=500.0,
        ),
        llm,
    )
    assert len(res.output["recommendations"]) == 1
    assert res.output["recommendations"][0]["material_id"] == "MAT-STEEL-EAF-REC"
    assert res.output["recommendations"][0]["estimated_annual_tco2e_saved"] == pytest.approx(760.0)
    assert any("unverified material_id" in w.lower() for w in res.warnings)


async def test_materials_eval_dataset_passes_harness() -> None:
    orchestrator = AgentOrchestrator(
        registry=build_default_registry(),
        llm=FakeLLMProvider(responder=default_mock_responder),
        store=SQLiteRunLogStore(":memory:"),
    )
    harness = EvaluationHarness(orchestrator)
    summary = await harness.run_dataset(MATERIALS_DATASET)

    assert summary.total_cases == 2
    assert summary.passed_cases == 2
    assert summary.accuracy_rate == 1.0
    assert summary.hallucination_rate == 0.0
