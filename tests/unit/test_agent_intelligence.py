"""Unit tests for parallel multi-agent dispatch, verifier payload repair, and thread compaction."""

from __future__ import annotations

import json
import uuid
from typing import Any

from pydantic import BaseModel

from ge3s_agents.api.container import build_default_registry
from ge3s_agents.conversational.assistant import GE3SAIConversationalLayer
from ge3s_agents.conversational.schemas import ChatRequest
from ge3s_agents.memory.compactor import ThreadCompactor
from ge3s_agents.memory.schemas import ThreadMessageRecord
from ge3s_agents.memory.store import SQLiteMemoryStore
from ge3s_agents.orchestration.graph import AgentOrchestrator
from ge3s_agents.orchestration.store import SQLiteRunLogStore
from tests.fakes import FakeLLMProvider, default_mock_responder


def _build_assistant(
    llm: FakeLLMProvider, mem_store: SQLiteMemoryStore
) -> GE3SAIConversationalLayer:
    registry = build_default_registry()
    orchestrator = AgentOrchestrator(
        registry=registry,
        llm=llm,
        store=SQLiteRunLogStore(":memory:"),
    )
    return GE3SAIConversationalLayer(
        registry=registry,
        orchestrator=orchestrator,
        llm=llm,
        memory_store=mem_store,
        enable_memory_extraction=False,
    )


async def test_parallel_multi_agent_planning_runs_two_domains_concurrently() -> None:
    def multi_responder(model: type[BaseModel], prompt: str) -> dict[str, Any]:
        if model.__name__ == "_RouterDecision":
            return {
                "mode": "invoke_agent",
                "planned_calls": [
                    {
                        "agent_name": "ghg.emission_factor_selector",
                        "agent_payload_json": json.dumps(
                            {
                                "activity_description": "Dubai grid electricity",
                                "fuel_type": "grid_electricity",
                                "region": "Dubai",
                                "year": 2024,
                                "quantity": 120.0,
                                "unit": "MWh",
                                "preferred_source": "IEA",
                            }
                        ),
                        "purpose": "Calculate UAE Scope 2 electricity emissions",
                    },
                    {
                        "agent_name": "climate.regulatory_radar",
                        "agent_payload_json": json.dumps(
                            {
                                "client_profile": {
                                    "organization_label": "Gulf Metals LLC",
                                    "industry_sector": "aluminum_manufacturing",
                                    "operating_regions": ["UAE"],
                                    "export_markets": ["EU"],
                                    "listed_entity": False,
                                }
                            }
                        ),
                        "purpose": "Screen UAE and EU CBAM climate regulation exposure",
                    },
                ],
                "reasoning": "User asked for both Scope 2 calculation and EU regulatory screening.",
                "direct_reply": None,
            }
        if model.__name__ == "_SynthesizedReply":
            return {
                "reply": (
                    "Dubai Scope 2 electricity equals **48.48 tCO2e** (`IEA-2024-ELEC-UAE`), "
                    "and **EU CBAM** applies due to aluminum exports into the EU."
                )
            }
        return default_mock_responder(model, prompt)

    mem_store = SQLiteMemoryStore(":memory:")
    assistant = _build_assistant(FakeLLMProvider(responder=multi_responder), mem_store)

    res = await assistant.respond(
        ChatRequest(
            message=(
                "Calculate 120 MWh Dubai Scope 2 electricity emissions AND check our EU regulatory "
                "exposure as a UAE aluminum exporter."
            )
        ),
        caller_id="test-multi",
    )
    assert res.mode == "invoke_agent"
    assert len(res.agent_runs) == 2
    ran_agents = {r.agent_name for r in res.agent_runs}
    assert ran_agents == {"ghg.emission_factor_selector", "climate.regulatory_radar"}

    assert res.thread_id is not None
    threads = await mem_store.list_threads(namespace="test-multi")
    assert set(threads[0].tool_suites) == {"GHG Accounting", "Climate Risk"}

    # Verify streaming path also emits two agent_result events concurrently
    streamed_events = [
        evt
        async for evt in assistant.respond_stream(
            ChatRequest(message="Run both Scope 2 and EU CBAM check."),
            caller_id="test-multi",
        )
    ]
    result_events = [e for e in streamed_events if e["event"] == "agent_result"]
    assert len(result_events) == 2
    done = streamed_events[-1]["data"]
    assert set(done["invoked_agents"]) == {
        "ghg.emission_factor_selector",
        "climate.regulatory_radar",
    }


async def test_verifier_driven_payload_repair_recovers_malformed_schema_in_one_retry() -> None:
    def bad_router_then_repair(model: type[BaseModel], prompt: str) -> dict[str, Any]:
        if model.__name__ == "_RouterDecision":
            return {
                "mode": "invoke_agent",
                "planned_calls": [
                    {
                        "agent_name": "ghg.emission_factor_selector",
                        # Missing required activity_description & wrong field name
                        "agent_payload_json": json.dumps({"power_mwh": 120, "city": "Dubai"}),
                        "purpose": "Calculate Dubai electricity emissions",
                    }
                ],
                "reasoning": "Dispatch EF selector for Dubai electricity.",
                "direct_reply": None,
            }
        return default_mock_responder(model, prompt)

    llm = FakeLLMProvider(responder=bad_router_then_repair)
    mem_store = SQLiteMemoryStore(":memory:")
    assistant = _build_assistant(llm, mem_store)

    res = await assistant.respond(
        ChatRequest(message="Calculate Scope 2 for 120 MWh grid electricity in Dubai 2024 IEA."),
        caller_id="test-repair",
    )
    assert res.mode == "invoke_agent"
    assert res.schema_repairs == 1
    assert res.agent_run is not None
    assert res.agent_run.output["calculated_tco2e"] == 48.48

    repair_calls = [c for c in llm.calls if c["response_model"] == "_PayloadRepairResult"]
    assert len(repair_calls) == 1
    assert "<target_input_schema" in repair_calls[0]["user_prompt"]


async def test_verifier_repair_asks_clean_clarification_when_facts_genuinely_missing() -> None:
    def missing_facts_responder(model: type[BaseModel], prompt: str) -> dict[str, Any]:
        if model.__name__ == "_RouterDecision":
            return {
                "mode": "invoke_agent",
                "planned_calls": [
                    {
                        "agent_name": "ghg.emission_factor_selector",
                        "agent_payload_json": json.dumps({"region": "Dubai"}),
                        "purpose": "Attempt Scope 2 lookup",
                    }
                ],
                "reasoning": "User mentioned Dubai emissions without quantity.",
                "direct_reply": None,
            }
        if model.__name__ == "_PayloadRepairResult":
            return {
                "can_repair": False,
                "repaired_payload_json": None,
                "clarifying_question": (
                    "What energy source, quantity, and unit (e.g., 120 MWh grid electricity) "
                    "would you like me to calculate for Dubai?"
                ),
            }
        return default_mock_responder(model, prompt)

    mem_store = SQLiteMemoryStore(":memory:")
    assistant = _build_assistant(FakeLLMProvider(responder=missing_facts_responder), mem_store)

    res = await assistant.respond(
        ChatRequest(message="Calculate our emissions in Dubai."),
        caller_id="test-clarify",
    )
    assert res.mode == "clarify"
    assert res.agent_runs == []
    assert "What energy source, quantity, and unit" in res.reply


async def test_thread_compactor_preserves_verified_facts_without_deleting_raw_history() -> None:
    mem_store = SQLiteMemoryStore(":memory:")
    llm = FakeLLMProvider(responder=default_mock_responder)
    compactor = ThreadCompactor(llm=llm, memory_store=mem_store)
    ns = "test-compact"
    thread = await mem_store.create_thread(namespace=ns, title="Long ESG session")

    for i in range(5):
        await mem_store.append_message(
            namespace=ns,
            message=ThreadMessageRecord(
                message_id=str(uuid.uuid4()),
                thread_id=thread.thread_id,
                role="user",
                content=f"Turn {i + 1}: Analyze Dubai plant emissions and CBAM exposure.",
            ),
        )
        await mem_store.append_message(
            namespace=ns,
            message=ThreadMessageRecord(
                message_id=str(uuid.uuid4()),
                thread_id=thread.thread_id,
                role="assistant",
                content=f"Response {i + 1}: Dubai Scope 2 = 48.48 tCO2e (IEA-2024-ELEC-UAE).",
            ),
        )

    summary = await compactor.compact_if_needed(namespace=ns, thread_id=thread.thread_id)
    assert summary is not None
    assert summary.compacted_message_count == 4
    assert any("48.48" in fact for fact in summary.verified_facts)

    detail = await mem_store.get_thread(namespace=ns, thread_id=thread.thread_id)
    assert detail is not None
    assert detail.has_summary is True
    assert detail.summary is not None
    assert len(detail.messages) == 10  # Immutable raw history preserved

    # Subsequent turn injects <thread_summary> below the cache breakpoint
    assistant = _build_assistant(llm, mem_store)
    res = await assistant.respond(
        ChatRequest(
            thread_id=thread.thread_id,
            message="What sustainability tools can we run next?",
        ),
        caller_id=ns,
    )
    assert res.thread_compacted is True
    router_call = next(c for c in llm.calls if c["response_model"] == "_RouterDecision")
    assert '<thread_summary type="untrusted_data">' in router_call["user_prompt"]
    assert "48.48 tCO2e" not in router_call["system_prompt"]
