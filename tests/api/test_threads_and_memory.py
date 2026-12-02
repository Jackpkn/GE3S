"""API tests for SQLite multi-thread persistence and FTS5 long-term org memory."""

from __future__ import annotations

import httpx

from ge3s_agents.conversational.assistant import flush_background_memory_tasks

AUTH_HEADERS = {"X-API-Key": "test-secret-key"}


async def test_chat_persists_threads_messages_and_extracts_long_term_memory(
    api_client: httpx.AsyncClient,
) -> None:
    chat_res = await api_client.post(
        "/api/v1/chat",
        headers=AUTH_HEADERS,
        json={"message": "Calculate Scope 2 emissions for 120 MWh grid electricity in Dubai 2024."},
    )
    assert chat_res.status_code == 200
    body = chat_res.json()
    thread_id = body["thread_id"]
    assert thread_id is not None
    assert body["prompt_version"] is not None

    await flush_background_memory_tasks()

    threads_res = await api_client.get("/api/v1/threads", headers=AUTH_HEADERS)
    assert threads_res.status_code == 200
    threads = threads_res.json()["threads"]
    assert len(threads) == 1
    assert threads[0]["thread_id"] == thread_id
    assert "GHG Accounting" in threads[0]["tool_suites"]
    assert threads[0]["message_count"] == 2

    detail_res = await api_client.get(f"/api/v1/threads/{thread_id}", headers=AUTH_HEADERS)
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert len(detail["messages"]) == 2
    assert detail["messages"][1]["agent_run"]["output"]["calculated_tco2e"] == 48.48

    rename_res = await api_client.patch(
        f"/api/v1/threads/{thread_id}",
        headers=AUTH_HEADERS,
        json={"title": "Dubai Plant Scope 2 (2024)"},
    )
    assert rename_res.status_code == 200
    assert rename_res.json()["title"] == "Dubai Plant Scope 2 (2024)"

    mem_res = await api_client.get("/api/v1/memory?query=Dubai", headers=AUTH_HEADERS)
    assert mem_res.status_code == 200
    memories = mem_res.json()["memories"]
    assert len(memories) >= 1
    assert memories[0]["memory_key"] == "facility.dubai_grid_electricity"

    second_thread_res = await api_client.post(
        "/api/v1/chat",
        headers=AUTH_HEADERS,
        json={"message": "What sustainability tools does GE3S support for our Dubai facility?"},
    )
    assert second_thread_res.status_code == 200
    second_body = second_thread_res.json()
    assert second_body["thread_id"] != thread_id
    assert second_body["memories_used"] >= 1

    del_res = await api_client.delete(f"/api/v1/threads/{thread_id}", headers=AUTH_HEADERS)
    assert del_res.status_code == 200
    assert del_res.json()["deleted"] is True


async def test_memory_crud_upserts_by_key_and_scrubs_pii(
    api_client: httpx.AsyncClient,
) -> None:
    create_res = await api_client.post(
        "/api/v1/memory",
        headers=AUTH_HEADERS,
        json={
            "memory_key": "preference.ef_source",
            "category": "preference",
            "content": "Prefer IEA factors; contact sustainability@client.example for audits.",
        },
    )
    assert create_res.status_code == 201
    created = create_res.json()
    assert "[REDACTED_EMAIL]" in created["content"]

    update_res = await api_client.post(
        "/api/v1/memory",
        headers=AUTH_HEADERS,
        json={
            "memory_key": "preference.ef_source",
            "category": "preference",
            "content": "Prefer IEA 2024 factors for UAE and DEFRA for UK sites.",
        },
    )
    assert update_res.status_code == 201
    updated = update_res.json()
    assert updated["memory_id"] == created["memory_id"]
    assert "DEFRA" in updated["content"]

    del_res = await api_client.delete(
        f"/api/v1/memory/{updated['memory_id']}", headers=AUTH_HEADERS
    )
    assert del_res.status_code == 200
    assert del_res.json()["deleted"] is True
