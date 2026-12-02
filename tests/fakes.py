"""Reusable test doubles for deterministic offline testing."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator, Callable
from typing import Any

from pydantic import BaseModel

from ge3s_agents.llm.base import LLMResult, ModelTier, StreamChunk, TokenUsage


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
        cacheable_context: str | None = None,
        enable_cache: bool = True,
    ) -> LLMResult[T]:
        self.calls.append(
            {
                "response_model": response_model.__name__,
                "tier": tier,
                "system_prompt": system_prompt,
                "cacheable_context": cacheable_context,
                "enable_cache": enable_cache,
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

    async def stream_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        tier: ModelTier = "fast",
        max_tokens: int = 1536,
        temperature: float = 0.0,
        cacheable_context: str | None = None,
        enable_cache: bool = True,
    ) -> AsyncIterator[StreamChunk]:
        self.calls.append(
            {
                "response_model": "stream_text",
                "tier": tier,
                "system_prompt": system_prompt,
                "cacheable_context": cacheable_context,
                "enable_cache": enable_cache,
                "user_prompt": user_prompt,
            }
        )
        model_id = self.resolve_model(tier)
        has_agent_data = (
            "<agent_results" in user_prompt
            or "<agent_output" in user_prompt
            or "agent_output" in user_prompt
        )
        if has_agent_data:
            tco2e = _extract_calculated_tco2e(user_prompt)
            parts = [
                "Matched IEA UAE grid electricity factor: ",
                "**120 MWh** equals ",
                f"**{tco2e} tCO2e**.",
            ]
        else:
            parts = [
                "GE3S AI coordinates ",
                "10 specialized agents ",
                "across 5 sustainability tools.",
            ]
        for piece in parts:
            yield StreamChunk(delta=piece, model_id=model_id)
        yield StreamChunk(
            done=True,
            usage=TokenUsage(input_tokens=210, output_tokens=45, cache_read_tokens=140),
            model_id=model_id,
        )


def _mock_sdm_normalisation() -> dict[str, Any]:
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
            {"target_field": "unit", "raw_value": "Megawatt-hours", "canonical_value": "mwh"},
            {"target_field": "region", "raw_value": "Dubai, UAE", "canonical_value": "UAE"},
        ],
        "unmapped_fields": [],
        "summary": (
            "Mapped heterogeneous site utility headers to SDM schema and converted MWh to kWh."
        ),
    }


def _mock_sdm_validation(prompt: str) -> dict[str, Any]:
    findings = json.loads(prompt).get("findings", [])
    remediations = [
        {
            "finding_id": f["finding_id"],
            "explanation": f"Row {f['row_index']} triggered {f['issue_type']} on {f['field']}.",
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


def _mock_esg_gap_eval(prompt: str) -> dict[str, Any]:
    data = json.loads(prompt)
    reqs = data.get("requirements", [])
    hint_codes = {
        (r.get("disclosure_code_hint") or "").strip().lower()
        for r in data.get("client_responses", [])
    }
    assessments = []
    for req in reqs:
        covered = req["code"].strip().lower() in hint_codes
        assessments.append(
            {
                "requirement_id": req["requirement_id"],
                "status": "compliant" if covered else "missing",
                "priority": "low" if covered else ("critical" if req["mandatory"] else "medium"),
                "matched_topics": [req["title"]] if covered else [],
                "missing_elements": [] if covered else req["required_elements"][:2],
                "rationale": (
                    f"Disclosure evidence covers {req['code']}."
                    if covered
                    else f"No disclosure submitted for {req['code']}."
                ),
                "recommended_action": (
                    f"Maintain audit trail for {req['code']}."
                    if covered
                    else f"Collect and report evidence for {req['code']}."
                ),
            }
        )
    return {
        "assessments": assessments,
        "executive_summary": f"Evaluated {len(reqs)} ESG disclosure requirements.",
    }


def _mock_climate_risk(prompt: str) -> dict[str, Any]:
    data = json.loads(prompt)
    assessments = []
    for asset in data.get("assets", []):
        for sc in data.get("requested_scenarios", []):
            for hr in data.get("requested_time_horizons", []):
                score = 82.0 if sc == "SSP5-8.5" else 64.0
                level = "severe" if score >= 80 else "high"
                assessments.append(
                    {
                        "asset_id": asset["asset_id"],
                        "scenario": sc,
                        "time_horizon": hr,
                        "overall_risk_level": level,
                        "overall_score": score,
                        "hazard_exposures": [
                            {
                                "hazard": "extreme_heat",
                                "risk_level": level,
                                "exposure_score": score,
                                "impact_summary": (
                                    f"Elevated thermal load at {asset['asset_id']} under {sc}."
                                ),
                                "adaptation_measure": "Upgrade passive cooling and HVAC headroom.",
                            }
                        ],
                    }
                )
    return {
        "assessments": assessments,
        "executive_summary": f"Assessed {len(assessments)} IPCC asset-scenario combinations.",
    }


def _mock_regulatory_radar(prompt: str) -> dict[str, Any]:
    data = json.loads(prompt)
    profile = data.get("client_profile", {})
    op_regions = {r.upper() for r in profile.get("operating_regions", [])}
    exports = {r.upper() for r in profile.get("export_markets", [])}
    exposures = []
    for reg in data.get("monitored_regulations", []):
        rid = reg["regulation_id"]
        juris = reg["jurisdiction"].upper()
        exporters = {r.upper() for r in reg.get("applies_to_exporters_into", [])}
        applicable = (
            juris == "GLOBAL"
            or juris in op_regions
            or bool(exporters & exports)
        )
        exposures.append(
            {
                "regulation_id": rid,
                "applicable": applicable,
                "exposure_level": "high" if applicable else "low",
                "triggers": [f"Match on {juris}"] if applicable else [],
                "impact_rationale": (
                    f"{reg['name']} applies based on client footprint."
                    if applicable
                    else f"No direct footprint trigger for {reg['name']}."
                ),
                "recommended_actions": (
                    [f"Prepare compliance disclosures for {rid}."] if applicable else []
                ),
            }
        )
    return {
        "exposures": exposures,
        "executive_summary": f"Screened {len(exposures)} monitored climate regulations.",
    }


def _mock_scoring_justification(prompt: str) -> dict[str, Any]:
    data = json.loads(prompt)
    justs = []
    for item in data.get("scores", []):
        ev_ids = [ev["evidence_id"] for ev in item.get("evidence", [])]
        justs.append(
            {
                "criterion_id": item["criterion_id"],
                "cited_evidence_ids": ev_ids,
                "strengths": [f"Verified evidence supports {item['criterion_name']}."],
                "weaknesses": ["Room to deepen quantitative Scope 3/value-chain coverage."],
                "rationale": (
                    f"Score of {item['score']} reflects verified disclosures for "
                    f"{item['criterion_name']}."
                ),
                "improvement_lever": "Expand primary data collection and third-party assurance.",
            }
        )
    return {
        "justifications": justs,
        "executive_summary": f"Drafted evidence-grounded rationales for {len(justs)} ESG scores.",
    }


def _mock_supplier_screening(prompt: str) -> dict[str, Any]:
    data = json.loads(prompt)
    pre_map = {p["supplier_id"]: p for p in data.get("deterministic_prescreen", [])}
    results = []
    for sup in data.get("suppliers", []):
        pre = pre_map[sup["supplier_id"]]
        flagged = bool(pre["must_flag_for_review"])
        score = float(pre["baseline_risk_floor"])
        tier = "critical" if score >= 80 else ("high" if flagged else "low")
        results.append(
            {
                "supplier_id": sup["supplier_id"],
                "risk_tier": tier,
                "risk_score": score,
                "flag_for_review": flagged,
                "additional_triggers": [],
                "rationale": (
                    f"Supplier {sup['supplier_id']} triggered sustainability review criteria."
                    if flagged
                    else f"Supplier {sup['supplier_id']} meets sustainability screening criteria."
                ),
                "due_diligence_actions": (
                    ["Conduct corrective-action audit before contract renewal."]
                    if flagged
                    else ["Annual certification check."]
                ),
            }
        )
    return {
        "results": results,
        "executive_summary": f"Screened {len(results)} suppliers against sustainability criteria.",
    }


def _mock_substitution_plan(prompt: str) -> dict[str, Any]:
    data = json.loads(prompt)
    top_k = int(data.get("request", {}).get("top_k", 2))
    candidates = data.get("catalog_candidates", [])
    picks = [
        {
            "material_id": c["material_id"],
            "adoption_rationale": f"{c['alternative_name']} delivers substantial CO2e reduction.",
            "implementation_steps": [
                "Request third-party EPD from shortlisted suppliers.",
                "Run pilot procurement batch and validate technical specs.",
            ],
        }
        for c in candidates[:top_k]
    ]
    return {
        "picks": picks,
        "executive_summary": f"Identified {len(picks)} lower-carbon catalog material alternatives.",
    }


def _extract_xml_section(prompt: str, tag: str) -> str:
    start_marker = f"<{tag}"
    idx = prompt.find(start_marker)
    if idx == -1:
        return ""
    gt = prompt.find(">", idx)
    end = prompt.find(f"</{tag}>", gt)
    if gt == -1 or end == -1:
        return ""
    return prompt[gt + 1 : end].strip()


def _extract_calculated_tco2e(prompt: str) -> Any:
    results_section = _extract_xml_section(prompt, "agent_results")
    if results_section:
        try:
            items = json.loads(results_section)
            if isinstance(items, list):
                for item in items:
                    val = item.get("output", {}).get("calculated_tco2e")
                    if val is not None:
                        return val
        except json.JSONDecodeError:
            pass
    section = _extract_xml_section(prompt, "agent_output")
    raw = section or prompt
    try:
        parsed = json.loads(raw)
        if "agent_output" in parsed:
            return parsed["agent_output"].get("calculated_tco2e")
        return parsed.get("calculated_tco2e")
    except json.JSONDecodeError:
        return None


def default_mock_responder(response_model: type[BaseModel], prompt: str) -> dict[str, Any]:
    """Provide valid structured fixtures for all 10 GE3S agents in offline tests."""
    name = response_model.__name__
    if name == "_LLMCompactedSummary":
        return {
            "session_goal": "Track Dubai facility Scope 2 emissions and EU compliance readiness.",
            "verified_facts": [
                "Dubai grid electricity 120 MWh = 48.48 tCO2e via IEA-2024-ELEC-UAE."
            ],
            "decisions": ["Use IEA 2024 grid emission factors for UAE sites."],
            "open_items": ["Review EU CBAM embedded emissions reporting timeline."],
        }
    if name == "_PayloadRepairResult":
        return {
            "can_repair": True,
            "repaired_payload_json": json.dumps(
                {
                    "activity_description": "Purchased electricity in Dubai",
                    "fuel_type": "grid_electricity",
                    "region": "Dubai",
                    "year": 2024,
                    "quantity": 120.0,
                    "unit": "MWh",
                    "preferred_source": "IEA",
                }
            ),
            "clarifying_question": None,
        }
    if name == "_MemoryExtractionBatch":
        user_text = _extract_xml_section(prompt, "user_input").lower()
        if "dubai" in user_text or "iea" in user_text or "120 mwh" in user_text:
            return {
                "memories": [
                    {
                        "memory_key": "facility.dubai_grid_electricity",
                        "category": "episodic",
                        "content": (
                            "Dubai facility 2024 Scope 2 electricity (120 MWh) calculated "
                            "at 48.48 tCO2e using IEA-2024-ELEC-UAE."
                        ),
                        "confidence": 0.96,
                    }
                ]
            }
        return {"memories": []}
    if name == "_RouterDecision":
        user_section = _extract_xml_section(prompt, "user_input")
        if user_section:
            msg = user_section.lower()
        else:
            msg = str(json.loads(prompt).get("user_message", "")).lower()
        if "electricity" in msg or "mwh" in msg or "diesel" in msg:
            return {
                "mode": "invoke_agent",
                "agent_name": "ghg.emission_factor_selector",
                "agent_payload_json": json.dumps(
                    {
                        "activity_description": "Purchased electricity in Dubai",
                        "fuel_type": "grid_electricity",
                        "region": "Dubai",
                        "year": 2024,
                        "quantity": 120.0,
                        "unit": "MWh",
                        "preferred_source": "IEA",
                    }
                ),
                "reasoning": "User asked for UAE electricity emissions calculation.",
                "direct_reply": None,
            }
        return {
            "mode": "direct_answer",
            "agent_name": None,
            "agent_payload_json": None,
            "reasoning": "General question about GE3S agents.",
            "direct_reply": (
                "GE3S AI coordinates 10 specialized agents across 5 sustainability tools."
            ),
        }
    if name == "_SynthesizedReply":
        tco2e = _extract_calculated_tco2e(prompt)
        return {
            "reply": (
                f"Matched IEA UAE grid electricity factor: **120 MWh** equals **{tco2e} tCO2e**."
            )
        }
    if name == "_LLMEFChoice":
        return {
            "ef_id": "IPCC-2024-R410A-GLOBAL",
            "confidence": 0.91,
            "rationale": "Chiller cooling gas top-up maps to IPCC R-410A fugitive factor.",
        }
    if name == "_LLMNormalisationPlan":
        return _mock_sdm_normalisation()
    if name == "_LLMValidationReview":
        return _mock_sdm_validation(prompt)
    if name == "_LLMGapEvaluation":
        return _mock_esg_gap_eval(prompt)
    if name == "_LLMJustificationReport":
        return _mock_scoring_justification(prompt)
    if name == "_LLMRiskScenarioResult":
        return _mock_climate_risk(prompt)
    if name == "_LLMRegulatoryRadarResult":
        return _mock_regulatory_radar(prompt)
    if name == "_LLMSupplierScreeningReport":
        return _mock_supplier_screening(prompt)
    if name == "_LLMSubstitutionPlan":
        return _mock_substitution_plan(prompt)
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
