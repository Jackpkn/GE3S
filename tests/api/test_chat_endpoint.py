"""API tests for the decoupled GE3S AI conversational /api/v1/chat endpoints."""

from __future__ import annotations

import json
from typing import Any

import httpx

AUTH_HEADERS = {"X-API-Key": "test-secret-key"}


def _parse_sse(raw_text: str) -> list[tuple[str, dict[str, Any]]]:
    events: list[tuple[str, dict[str, Any]]] = []
    for frame in raw_text.strip().split("\n\n"):
        if not frame.strip():
            continue
        event_name = "message"
        data_lines: list[str] = []
        for line in frame.splitlines():
            if line.startswith("event:"):
                event_name = line[6:].strip()
            elif line.startswith("data:"):
                data_lines.append(line[5:].strip())
        if data_lines:
            events.append((event_name, json.loads("\n".join(data_lines))))
    return events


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


async def test_chat_stream_emits_stage_events_agent_result_and_tokens(
    api_client: httpx.AsyncClient,
) -> None:
    res = await api_client.post(
        "/api/v1/chat/stream",
        headers=AUTH_HEADERS,
        json={"message": "Calculate Scope 2 emissions for 120 MWh grid electricity in Dubai 2024."},
    )
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/event-stream")

    events = _parse_sse(res.text)
    names = [name for name, _ in events]
    assert "status" in names
    assert "routing" in names
    assert "agent_result" in names
    assert names.count("token") >= 2
    assert names[-1] == "done"

    agent_event = next(data for name, data in events if name == "agent_result")
    assert agent_event["invoked_agent"] == "ghg.emission_factor_selector"
    assert agent_event["agent_run"]["output"]["calculated_tco2e"] == 48.48

    streamed_text = "".join(data["delta"] for name, data in events if name == "token")
    assert "48.48" in streamed_text

    done_event = events[-1][1]
    assert done_event["mode"] == "invoke_agent"
    assert done_event["total_tokens"] > 0
    assert done_event["total_ai_credits"] > 0


async def test_chat_stream_streams_direct_answer_tokens_without_agent(
    api_client: httpx.AsyncClient,
) -> None:
    res = await api_client.post(
        "/api/v1/chat/stream",
        headers=AUTH_HEADERS,
        json={"message": "What sustainability tools does GE3S support?"},
    )
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/event-stream")

    events = _parse_sse(res.text)
    names = [name for name, _ in events]
    assert "agent_result" not in names
    assert names.count("token") >= 2
    assert names[-1] == "done"

    streamed_text = "".join(data["delta"] for name, data in events if name == "token")
    assert "10 specialized agents" in streamed_text
    assert events[-1][1]["mode"] == "direct_answer"
