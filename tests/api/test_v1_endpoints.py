"""API integration tests for GE3S AI versioned FastAPI endpoints."""

from __future__ import annotations

import httpx

AUTH_HEADERS = {"X-API-Key": "test-secret-key"}


async def test_root_and_health_endpoints_return_metadata(api_client: httpx.AsyncClient) -> None:
    root_res = await api_client.get("/")
    assert root_res.status_code == 200
    assert root_res.json()["docs"] == "/docs"

    res = await api_client.get("/api/v1/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["registered_agents"] == 10
    assert "X-Request-ID" in res.headers


async def test_agents_endpoints_enforce_api_key_authentication(
    api_client: httpx.AsyncClient,
) -> None:
    res_missing = await api_client.get("/api/v1/agents")
    assert res_missing.status_code == 401
    assert res_missing.json()["error"]["code"] == "authentication_failed"

    res_bad = await api_client.get("/api/v1/agents", headers={"X-API-Key": "wrong"})
    assert res_bad.status_code == 401


async def test_agent_discovery_and_invocation_flow(api_client: httpx.AsyncClient) -> None:
    spec_res = await api_client.get("/api/v1/agents", headers=AUTH_HEADERS)
    assert spec_res.status_code == 200
    names = [a["name"] for a in spec_res.json()["agents"]]
    assert names == [
        "climate.regulatory_radar",
        "climate.risk_scenario",
        "esg.gap_analysis",
        "esg.scoring_justification",
        "ghg.emission_factor_selector",
        "ghg.report_narrative",
        "materials.substitution_recommender",
        "materials.supplier_screening",
        "sdm.data_normalisation",
        "sdm.data_validation",
    ]

    invoke_res = await api_client.post(
        "/api/v1/agents/ghg.emission_factor_selector/invoke",
        headers=AUTH_HEADERS,
        json={
            "source_layer": "ge3s_ai_conversational",
            "payload": {
                "activity_description": "Fleet diesel fuel",
                "fuel_type": "diesel",
                "region": "United States",
                "year": 2024,
                "quantity": 1000.0,
                "unit": "gallons",
                "preferred_source": "EPA",
            },
        },
    )
    assert invoke_res.status_code == 200
    data = invoke_res.json()
    assert data["status"] == "succeeded"
    assert data["output"]["matched_factor"]["ef_id"] == "EPA-2024-DIESEL-US"
    assert data["telemetry"]["llm_calls"] == 0

    runs_res = await api_client.get("/api/v1/agents/runs", headers=AUTH_HEADERS)
    assert runs_res.status_code == 200
    assert len(runs_res.json()["runs"]) == 1

    credits_res = await api_client.get("/api/v1/credits/estimates", headers=AUTH_HEADERS)
    assert credits_res.status_code == 200
    credits_body = credits_res.json()
    assert len(credits_body["tier_allocations"]) == 3
    assert len(credits_body["observed_telemetry"]) == 1


async def test_unknown_agent_and_invalid_payload_return_typed_errors(
    api_client: httpx.AsyncClient,
) -> None:
    not_found = await api_client.post(
        "/api/v1/agents/esg.nonexistent/invoke",
        headers=AUTH_HEADERS,
        json={"payload": {}},
    )
    assert not_found.status_code == 404
    assert not_found.json()["error"]["code"] == "agent_not_found"

    bad_payload = await api_client.post(
        "/api/v1/agents/ghg.report_narrative/invoke",
        headers=AUTH_HEADERS,
        json={"payload": {"reporting_year": 1900, "scope_1_tco2e": -5}},
    )
    assert bad_payload.status_code == 422
    assert bad_payload.json()["error"]["code"] == "validation_failed"
