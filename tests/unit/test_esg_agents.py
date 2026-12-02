"""Unit tests for Month 3-4 ESG Rating & Scoring Gap Analysis agent."""

from __future__ import annotations

from pathlib import Path

import pytest

from ge3s_agents.agents.esg.catalog import JsonESGFrameworkRepository, compute_framework_scores
from ge3s_agents.agents.esg.gap_analysis import GapAnalysisAgent
from ge3s_agents.agents.esg.justification_schemas import (
    ESGScoreInput,
    EvidenceItem,
    ScoringJustificationRequest,
)
from ge3s_agents.agents.esg.schemas import (
    ClientDisclosureResponse,
    GapAnalysisRequest,
    RequirementGapItem,
)
from ge3s_agents.agents.esg.scoring_justification import (
    ScoringJustificationAgent,
    compute_score_rollups,
)
from ge3s_agents.api.container import build_default_registry
from ge3s_agents.core.exceptions import ProviderTransientError
from ge3s_agents.evals.runner import EvaluationHarness
from ge3s_agents.orchestration.graph import AgentOrchestrator
from ge3s_agents.orchestration.store import SQLiteRunLogStore
from tests.fakes import FakeLLMProvider, default_mock_responder

ESG_DATASET = (
    Path(__file__).resolve().parents[2]
    / "src"
    / "ge3s_agents"
    / "evals"
    / "datasets"
    / "esg_cases.json"
)


def test_compute_framework_scores_calculates_exact_readiness() -> None:
    items = [
        RequirementGapItem(
            requirement_id="GRI-305-1",
            framework="GRI",
            code="GRI 305-1",
            pillar="Environmental",
            title="Scope 1",
            mandatory=True,
            status="compliant",
            priority="low",
            rationale="Covered.",
            recommended_action="Maintain records.",
        ),
        RequirementGapItem(
            requirement_id="GRI-305-2",
            framework="GRI",
            code="GRI 305-2",
            pillar="Environmental",
            title="Scope 2",
            mandatory=True,
            status="partial",
            priority="high",
            rationale="Missing market-based.",
            recommended_action="Add market-based Scope 2.",
        ),
        RequirementGapItem(
            requirement_id="ESRS-E1-1",
            framework="ESRS",
            code="ESRS E1-1",
            pillar="Environmental",
            title="Transition Plan",
            mandatory=True,
            status="missing",
            priority="critical",
            rationale="Not provided.",
            recommended_action="Draft Paris-aligned plan.",
        ),
    ]
    overall, scores = compute_framework_scores(items, ["GRI", "ESRS"])
    assert overall == pytest.approx(50.0)
    by_fw = {s.framework: s for s in scores}
    assert by_fw["GRI"].readiness_score_pct == pytest.approx(75.0)
    assert by_fw["ESRS"].readiness_score_pct == pytest.approx(0.0)


async def test_gap_analysis_drops_hallucinated_ids_and_retries_missing_ids() -> None:
    repo = JsonESGFrameworkRepository()
    agent = GapAnalysisAgent(repository=repo)
    req = GapAnalysisRequest(
        reporting_year=2024,
        frameworks=["SASB"],
        pillars=["Social"],
        client_responses=[
            ClientDisclosureResponse(
                topic="Safety",
                disclosure_code_hint="SASB 320a.1",
                response_text="TRIR was 0.8 with 0 fatalities.",
            )
        ],
    )

    # Hallucinated ID included alongside the valid catalog ID -> warned and dropped
    llm_with_extra = FakeLLMProvider(
        responses=[
            {
                "assessments": [
                    {
                        "requirement_id": "SASB-OHS-320A",
                        "status": "compliant",
                        "priority": "low",
                        "matched_topics": ["Safety"],
                        "missing_elements": [],
                        "rationale": "Safety metrics provided.",
                        "recommended_action": "Keep tracking.",
                    },
                    {
                        "requirement_id": "SASB-FAKE-999",
                        "status": "missing",
                        "priority": "critical",
                        "matched_topics": [],
                        "missing_elements": ["Fake"],
                        "rationale": "Hallucinated requirement.",
                        "recommended_action": "None.",
                    },
                ],
                "executive_summary": "Evaluated SASB Social safety disclosure.",
            }
        ]
    )
    res = await agent.execute(req, llm_with_extra)
    assert len(res.output["gaps"]) == 1
    assert any("unverified requirement_id" in w.lower() for w in res.warnings)

    # Omitted valid catalog ID -> raises ProviderTransientError for LangGraph retry
    llm_missing = FakeLLMProvider(
        responses=[
            {
                "assessments": [
                    {
                        "requirement_id": "SASB-FAKE-999",
                        "status": "missing",
                        "priority": "high",
                        "matched_topics": [],
                        "missing_elements": [],
                        "rationale": "Wrong ID.",
                        "recommended_action": "Retry.",
                    }
                ],
                "executive_summary": "Incomplete assessment.",
            }
        ]
    )
    with pytest.raises(ProviderTransientError, match="omitted required ESG assessments"):
        await agent.execute(req, llm_missing)


async def test_scoring_justification_computes_rollups_and_flags_fake_evidence() -> None:
    scores = [
        ESGScoreInput(
            criterion_id="ENV-1",
            pillar="Environmental",
            criterion_name="Carbon",
            score=80.0,
            weight_pct=60.0,
            evidence=[
                EvidenceItem(
                    evidence_id="EV-1",
                    document_name="audit.pdf",
                    excerpt="Verified 9% GHG reduction.",
                )
            ],
        ),
        ESGScoreInput(
            criterion_id="GOV-1",
            pillar="Governance",
            criterion_name="Board",
            score=90.0,
            weight_pct=40.0,
            evidence=[
                EvidenceItem(
                    evidence_id="EV-2",
                    document_name="charter.pdf",
                    excerpt="Quarterly board ESG review.",
                )
            ],
        ),
    ]
    overall, pillar_avgs = compute_score_rollups(scores)
    assert overall == pytest.approx(84.0)
    assert pillar_avgs == {"Environmental": 80.0, "Governance": 90.0}

    agent = ScoringJustificationAgent()
    bad_llm = FakeLLMProvider(
        responses=[
            {
                "justifications": [
                    {
                        "criterion_id": "ENV-1",
                        "cited_evidence_ids": ["EV-1", "EV-HALLUCINATED"],
                        "strengths": ["Verified GHG drop."],
                        "weaknesses": [],
                        "rationale": "Strong verified performance.",
                        "improvement_lever": "Add Scope 3.",
                    },
                    {
                        "criterion_id": "GOV-1",
                        "cited_evidence_ids": ["EV-2"],
                        "strengths": ["Board committee active."],
                        "weaknesses": [],
                        "rationale": "Solid governance structure.",
                        "improvement_lever": "Link executive pay to ESG KPIs.",
                    },
                ],
                "executive_summary": "Weighted ESG score is 84.",
            }
        ]
    )
    res = await agent.execute(
        ScoringJustificationRequest(reporting_year=2024, scores=scores),
        bad_llm,
    )
    assert res.output["evidence_grounding_verified"] is False
    assert res.output["unverified_evidence_ids"] == ["EV-HALLUCINATED"]
    assert res.output["justifications"][0]["cited_evidence_ids"] == ["EV-1"]


async def test_esg_eval_dataset_passes_harness() -> None:
    orchestrator = AgentOrchestrator(
        registry=build_default_registry(),
        llm=FakeLLMProvider(responder=default_mock_responder),
        store=SQLiteRunLogStore(":memory:"),
    )
    harness = EvaluationHarness(orchestrator)
    summary = await harness.run_dataset(ESG_DATASET)

    assert summary.total_cases == 3
    assert summary.passed_cases == 3
    assert summary.accuracy_rate == 1.0
    assert summary.hallucination_rate == 0.0
