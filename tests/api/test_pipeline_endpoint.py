"""API integration tests for the gated SDM -> GHG multi-agent LangGraph pipeline."""

from __future__ import annotations

import httpx

AUTH_HEADERS = {"X-API-Key": "test-secret-key"}


async def test_sdm_to_ghg_pipeline_completes_end_to_end(api_client: httpx.AsyncClient) -> None:
    res = await api_client.post(
        "/api/v1/pipelines/sdm-to-ghg",
        headers=AUTH_HEADERS,
        json={
            "organization_label": "Client Logistics Group A",
            "reporting_year": 2024,
            "records": [
                {
                    "Site Code": "DXB-WH-01",
                    "Billing Month": "Jan 2024",
                    "Utility Metric": "Grid Power",
                    "Consumption": 12.5,
                    "Units": "Megawatt-hours",
                    "Location": "Dubai, UAE",
                },
                {
                    "Site Code": "DXB-WH-01",
                    "Billing Month": "Feb 2024",
                    "Utility Metric": "Grid Power",
                    "Consumption": 14.0,
                    "Units": "Megawatt-hours",
                    "Location": "Dubai, UAE",
                },
            ],
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "completed"
    assert body["validation"]["ready_for_reporting"] is True
    assert len(body["emission_factors"]) == 2
    assert body["emission_factors"][0]["matched_factor"]["ef_id"] == "IEA-2024-ELEC-UAE"
    assert body["narrative"] is not None
    assert len(body["stages"]) == 5


async def test_sdm_to_ghg_pipeline_blocks_dirty_data_before_report_layer(
    api_client: httpx.AsyncClient,
) -> None:
    res = await api_client.post(
        "/api/v1/pipelines/sdm-to-ghg",
        headers=AUTH_HEADERS,
        json={
            "organization_label": "Client Logistics Group A",
            "reporting_year": 2024,
            "records": [
                {
                    "Site Code": "DXB-WH-01",
                    "Billing Month": "Jan 2024",
                    "Utility Metric": "Grid Power",
                    "Consumption": 12.5,
                    "Units": "Megawatt-hours",
                    "Location": "Dubai, UAE",
                },
                {
                    "Site Code": "DXB-WH-01",
                    "Billing Month": "Jan 2024",
                    "Utility Metric": "Grid Power",
                    "Consumption": -5.0,
                    "Units": "Megawatt-hours",
                    "Location": "Dubai, UAE",
                },
            ],
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "blocked_at_validation"
    assert body["validation"]["ready_for_reporting"] is False
    assert body["emission_factors"] == []
    assert body["narrative"] is None
    assert [s["stage"] for s in body["stages"]] == ["normalise", "validate"]
