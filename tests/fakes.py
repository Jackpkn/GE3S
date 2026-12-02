"""Reusable test doubles for deterministic offline testing."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from pydantic import BaseModel

from ge3s_agents.llm.base import LLMResult, ModelTier, TokenUsage


class FakeLLMProvider:
    """Controllable LLM mock for deterministic unit, retry, and API testing."""

    provider_name = "mock"

    def __init__(
        self,
        *,
        responses: list[dict[str, Any] | Exception] | None = None,
        responder: Callable[[type[BaseModel], str], dict[str, Any]] | None = None,
    ) -> None:
        self._queue: list[dict[str, Any] | Exception] = list(responses or [])
        self._responder = responder
        self.calls: list[dict[str, Any]] = []

    def resolve_model(self, tier: ModelTier = "standard") -> str:
        return "claude-haiku-4-5-20251001" if tier == "fast" else "claude-sonnet-4-6"

    async def generate_structured[T: BaseModel](
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[T],
        tier: ModelTier = "standard",
        max_tokens: int = 2048,
        temperature: float = 0.0,
    ) -> LLMResult[T]:
        self.calls.append(
            {
                "response_model": response_model.__name__,
                "tier": tier,
                "user_prompt": user_prompt,
            }
        )
        if self._queue:
            next_item = self._queue.pop(0)
            if isinstance(next_item, Exception):
                raise next_item
            payload = next_item
        elif self._responder is not None:
            payload = self._responder(response_model, user_prompt)
        else:
            raise AssertionError(f"No mocked response configured for {response_model.__name__}")

        return LLMResult(
            parsed=response_model.model_validate(payload),
            usage=TokenUsage(input_tokens=420, output_tokens=180),
            model_id=self.resolve_model(tier),
            provider=self.provider_name,
            latency_ms=12.5,
        )


def default_mock_responder(response_model: type[BaseModel], prompt: str) -> dict[str, Any]:
    """Provide valid structured fixtures for GHG and SDM agents during offline tests."""
    name = response_model.__name__
    if name == "_LLMEFChoice":
        return {
            "ef_id": "IPCC-2024-R410A-GLOBAL",
            "confidence": 0.91,
            "rationale": "Chiller cooling gas top-up maps to IPCC R-410A fugitive factor.",
        }
    if name == "_LLMNormalisationPlan":
        return {
            "field_mappings": [
                {
                    "source_field": "Site Code",
                    "target_field": "facility_id",
                    "rationale": "Facility identifier column.",
                },
                {
                    "source_field": "Billing Month",
                    "target_field": "period",
                    "rationale": "Monthly reporting period.",
                },
                {
                    "source_field": "Utility Metric",
                    "target_field": "kpi_name",
                    "rationale": "KPI name column.",
                },
                {
                    "source_field": "Consumption",
                    "target_field": "value",
                    "detected_unit": "mwh",
                    "target_unit": "kwh",
                    "rationale": "Energy quantity converted from MWh to kWh.",
                },
                {
                    "source_field": "Units",
                    "target_field": "unit",
                    "rationale": "Source unit label.",
                },
                {
                    "source_field": "Location",
                    "target_field": "region",
                    "rationale": "Facility region.",
                },
            ],
            "value_translations": [
                {"target_field": "period", "raw_value": "Jan 2024", "canonical_value": "2024-01"},
                {"target_field": "period", "raw_value": "Feb 2024", "canonical_value": "2024-02"},
                {
                    "target_field": "kpi_name",
                    "raw_value": "Grid Power",
                    "canonical_value": "grid_electricity",
                },
                {
                    "target_field": "unit",
                    "raw_value": "Megawatt-hours",
                    "canonical_value": "mwh",
                },
                {
                    "target_field": "region",
                    "raw_value": "Dubai, UAE",
                    "canonical_value": "UAE",
                },
            ],
            "unmapped_fields": [],
            "summary": (
                "Mapped heterogeneous site utility headers to SDM schema and converted MWh to kWh."
            ),
        }
    if name == "_LLMValidationReview":
        data = json.loads(prompt)
        findings = data.get("findings", [])
        remediations = [
            {
                "finding_id": f["finding_id"],
                "explanation": (
                    f"Row {f['row_index']} triggered {f['issue_type']} on field {f['field']}."
                ),
                "suggested_fix": f"Correct {f['field']} on row {f['row_index']} before reporting.",
            }
            for f in findings
        ]
        summary = (
            "Dataset passed all validation rules and is ready for reporting."
            if not findings
            else f"Detected {len(findings)} data quality issue(s) blocking report submission."
        )
        return {"remediations": remediations, "executive_summary": summary}
    return {
        "sections": [
            {
                "section_id": "executive_summary",
                "title": "Executive Summary",
                "commentary": (
                    "Total 2024 emissions reached 1,000 tCO2e, down 9.09% versus the 1,100 tCO2e "
                    "prior-year baseline toward the 15% reduction target."
                ),
                "cited_figures": ["1,000 tCO2e", "9.09%", "1,100 tCO2e"],
            },
            {
                "section_id": "scope_1_analysis",
                "title": "Scope 1 Analysis",
                "commentary": (
                    "Scope 1 emissions totalled 420.5 tCO2e (42.05% share), led by Mobile Fleet "
                    "Diesel at 350 tCO2e."
                ),
                "cited_figures": ["420.5 tCO2e", "42.05%", "350 tCO2e"],
            },
            {
                "section_id": "scope_2_analysis",
                "title": "Scope 2 Analysis",
                "commentary": (
                    "Scope 2 purchased electricity accounted for 310 tCO2e (31.0% share), "
                    "reflecting an 11.2% year-over-year decrease."
                ),
                "cited_figures": ["310 tCO2e", "31.0%", "11.2%"],
            },
        ]
    }
