"""API tests for the decoupled GE3S AI conversational /api/v1/chat endpoint."""

from __future__ import annotations

import httpx

AUTH_HEADERS = {"X-API-Key": "test-secret-key"}


async def test_chat_routes_emission_query_to_task_specific_agent(
    api_client: httpx.AsyncClient,
) -> None:
    res = await api_client.post(
        "/api/v1/chat",
        headers=AUTH_HEADERS,
        json={"message": "Calculate Scope 2 emissions for 120 MWh grid electricity in Dubai 2024."},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["mode"] == "invoke_agent"
    assert body["invoked_agent"] == "ghg.emission_factor_selector"
    assert body["tool_suite"] == "GHG Accounting"
    assert body["agent_run"]["output"]["calculated_tco2e"] == 48.48
    assert "48.48" in body["reply"]


async def test_chat_answers_general_question_directly_without_invoking_agent(
    api_client: httpx.AsyncClient,
) -> None:
    res = await api_client.post(
        "/api/v1/chat",
        headers=AUTH_HEADERS,
        json={"message": "What sustainability tools does GE3S support?"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["mode"] == "direct_answer"
    assert body["invoked_agent"] is None
    assert body["agent_run"] is None
