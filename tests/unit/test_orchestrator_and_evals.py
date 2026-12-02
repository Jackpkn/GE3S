"""Tests for LangGraph orchestration retries, audit persistence, and evaluation harness."""

from __future__ import annotations

import pytest

from ge3s_agents.api.container import build_default_registry
from ge3s_agents.core.exceptions import ProviderConfigError, ProviderTransientError
from ge3s_agents.evals.runner import DEFAULT_GHG_DATASET, EvaluationHarness
from ge3s_agents.orchestration.graph import AgentOrchestrator
from ge3s_agents.orchestration.store import SQLiteRunLogStore
from tests.fakes import FakeLLMProvider, default_mock_responder


async def test_orchestrator_retries_transient_provider_errors_via_langgraph() -> None:
    llm = FakeLLMProvider(
        responses=[
            ProviderTransientError("Bedrock throttled request"),
            {
                "ef_id": "IPCC-2024-R410A-GLOBAL",
                "confidence": 0.9,
                "rationale": "Matched after transient retry.",
            },
        ]
    )
    store = SQLiteRunLogStore(":memory:")
    orchestrator = AgentOrchestrator(
        registry=build_default_registry(),
        llm=llm,
        store=store,
        max_retries=3,
    )

    envelope = await orchestrator.invoke(
        agent_name="ghg.emission_factor_selector",
        payload={
            "activity_description": "Chiller gas top-up reported by ops@client.ae",
            "fuel_type": "cooling_gas_blend",
            "region": "UAE",
            "year": 2024,
            "quantity": 5.0,
            "unit": "kg",
        },
        caller_id="test_suite",
    )

    assert len(llm.calls) == 2
    assert envelope.status == "succeeded"
    assert envelope.output["matched_factor"]["ef_id"] == "IPCC-2024-R410A-GLOBAL"
    assert envelope.telemetry.pii_redactions == 1
    runs = await store.list_recent()
    assert len(runs) == 1
    assert runs[0].status == "succeeded"


async def test_orchestrator_does_not_retry_non_retryable_config_errors() -> None:
    llm = FakeLLMProvider(responses=[ProviderConfigError("Invalid credentials")])
    store = SQLiteRunLogStore(":memory:")
    orchestrator = AgentOrchestrator(
        registry=build_default_registry(),
        llm=llm,
        store=store,
        max_retries=3,
    )

    with pytest.raises(ProviderConfigError):
        await orchestrator.invoke(
            agent_name="ghg.emission_factor_selector",
            payload={
                "activity_description": "Unknown specialty solvent combustion",
                "fuel_type": "unmapped_solvent",
                "region": "UAE",
                "year": 2024,
            },
        )

    assert len(llm.calls) == 1
    runs = await store.list_recent()
    assert len(runs) == 1
    assert runs[0].status == "failed"
    assert runs[0].error_code == "provider_configuration_error"


async def test_evaluation_harness_runs_ghg_dataset() -> None:
    store = SQLiteRunLogStore(":memory:")
    orchestrator = AgentOrchestrator(
        registry=build_default_registry(),
        llm=FakeLLMProvider(responder=default_mock_responder),
        store=store,
    )
    harness = EvaluationHarness(orchestrator)
    summary = await harness.run_dataset(DEFAULT_GHG_DATASET)

    assert summary.total_cases == 5
    assert summary.passed_cases == 5
    assert summary.accuracy_rate == 1.0
    assert summary.hallucination_rate == 0.0
    assert summary.avg_latency_ms >= 0.0
