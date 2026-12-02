"""Agent #4: SDM Data Normalisation Agent (LLM semantic mapping + deterministic unit math)."""

from __future__ import annotations

import json
from typing import Any

from pydantic import BaseModel, Field

from ge3s_agents.agents.base import AgentExecutionResult, BaseAgent
from ge3s_agents.agents.sdm.schemas import (
    ColumnMapping,
    NormalisationRequest,
    NormalisationResponse,
    NormalisedRow,
)
from ge3s_agents.core.units import canonical_unit, convert_unit, is_known_unit
from ge3s_agents.llm.base import LLMProvider

_SYSTEM_PROMPT = (
    "You are an enterprise sustainability data engineer normalising heterogeneous client KPI "
    "records for GE3S Sustainable Data Management (SDM). "
    "Analyze the sample records, target_schema, and preferred_units. Return a semantic mapping "
    "plan: map each source column to its target_schema key, infer implicit units embedded in "
    "column names or unit columns, and provide clean value canonicalisations "
    "(ISO YYYY-MM/YYYY-MM-DD periods, snake_case KPI names, ISO region codes). "
    "CRITICAL UNIT RULE: For `value_translations` on `target_field='unit'`, translate each raw "
    "unit label ONLY into its TRUE SOURCE unit code (e.g., 'Megawatt-hours' -> 'mwh', "
    "'US Gal' -> 'gallon') — NEVER rewrite it to the converted target unit. Set `detected_unit` "
    "and `target_unit` on the `value` ColumnMapping; the deterministic unit engine performs the "
    "exact numeric conversion."
)


class _ValueTranslation(BaseModel):
    target_field: str = Field(description="Canonical target field (e.g., period, unit, region)")
    raw_value: str = Field(description="Exact raw string observed in input records")
    canonical_value: str = Field(description="Standardised canonical value")


class _LLMNormalisationPlan(BaseModel):
    field_mappings: list[ColumnMapping] = Field(min_length=1)
    value_translations: list[_ValueTranslation] = Field(default_factory=list)
    inferred_kpi_name: str | None = Field(
        default=None,
        description="Canonical snake_case kpi_name if implied by headers rather than a column.",
    )
    unmapped_fields: list[str] = Field(default_factory=list)
    summary: str = Field(min_length=10, max_length=1500)


def _coerce_float(raw: Any) -> float | None:
    if isinstance(raw, bool) or raw is None:
        return None
    if isinstance(raw, (int, float)):
        return float(raw)
    if isinstance(raw, str):
        cleaned = raw.replace(",", "").strip()
        try:
            return float(cleaned)
        except ValueError:
            return None
    return None


class DataNormalisationAgent(BaseAgent[NormalisationRequest, NormalisationResponse]):
    """Convert heterogeneous client data inputs into standardised SDM units and formats."""

    name = "sdm.data_normalisation"
    tool_suite = "SDM"
    description = (
        "Convert heterogeneous client KPI records into standardised units, fields, and formats."
    )
    priority = "High"
    phase = "Month 2-3"
    input_model = NormalisationRequest
    output_model = NormalisationResponse

    async def execute(
        self,
        payload: NormalisationRequest,
        llm: LLMProvider,
    ) -> AgentExecutionResult:
        headers = sorted({key for row in payload.records for key in row})
        distinct_strings: dict[str, list[str]] = {}
        for key in headers:
            vals = sorted(
                {str(row[key]) for row in payload.records if isinstance(row.get(key), str)}
            )
            distinct_strings[key] = vals[:20]

        user_prompt = json.dumps(
            {
                "source_headers": headers,
                "distinct_string_values": distinct_strings,
                "sample_records": payload.records[:5],
                "target_schema": payload.target_schema,
                "preferred_units": payload.preferred_units,
            },
            indent=2,
        )

        llm_res = await llm.generate_structured(
            system_prompt=_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            response_model=_LLMNormalisationPlan,
            tier="fast",
            max_tokens=1536,
            temperature=0.0,
        )
        plan = llm_res.parsed
        warnings: list[str] = []
        normalised_rows = self._apply_plan(payload, plan, warnings)

        response = NormalisationResponse(
            field_mappings=plan.field_mappings,
            records=normalised_rows,
            unmapped_fields=plan.unmapped_fields,
            summary=plan.summary,
        )
        return AgentExecutionResult(
            output=response.model_dump(),
            usage=llm_res.usage,
            model_id=llm_res.model_id,
            provider=llm_res.provider,
            llm_calls=1,
            warnings=warnings,
        )

    def _apply_plan(
        self,
        payload: NormalisationRequest,
        plan: _LLMNormalisationPlan,
        warnings: list[str],
    ) -> list[NormalisedRow]:
        translations: dict[tuple[str, str], str] = {
            (t.target_field, t.raw_value): t.canonical_value for t in plan.value_translations
        }
        value_mapping = next(
            (m for m in plan.field_mappings if m.target_field == "value"),
            None,
        )

        unit_mapping = next(
            (m for m in plan.field_mappings if m.target_field == "unit"),
            None,
        )

        rows_out: list[NormalisedRow] = []
        for idx, raw_row in enumerate(payload.records):
            norm: dict[str, Any] = {}
            notes: list[str] = []

            for mapping in plan.field_mappings:
                if mapping.source_field not in raw_row:
                    continue
                val = raw_row[mapping.source_field]
                if isinstance(val, str):
                    val = translations.get((mapping.target_field, val), val.strip())
                norm[mapping.target_field] = val

            if "kpi_name" not in norm and plan.inferred_kpi_name:
                norm["kpi_name"] = plan.inferred_kpi_name

            unit_converted = False
            conv_factor: float | None = None
            raw_source_unit = (
                raw_row.get(unit_mapping.source_field)
                if unit_mapping and unit_mapping.source_field in raw_row
                else None
            )
            source_unit = self._resolve_source_unit(
                raw_source_unit=raw_source_unit,
                translated_unit=norm.get("unit"),
                value_mapping=value_mapping,
            )
            target_unit = self._resolve_target_unit(
                source_unit,
                value_mapping,
                payload.preferred_units,
            )

            if "value" in norm:
                numeric = _coerce_float(norm["value"])
                if numeric is not None:
                    norm["value"] = numeric
                    if source_unit and target_unit:
                        converted = convert_unit(numeric, str(source_unit), target_unit)
                        if converted is not None:
                            new_val, factor, canon_dst = converted
                            norm["value"] = new_val
                            norm["unit"] = canon_dst
                            unit_converted = factor != 1.0
                            conv_factor = factor
                        else:
                            norm["unit"] = canonical_unit(str(source_unit))
                            msg = (
                                f"Row {idx}: could not convert '{source_unit}' to '{target_unit}'; "
                                "retained original numeric value."
                            )
                            notes.append(msg)
                            warnings.append(msg)
                    elif source_unit:
                        norm["unit"] = canonical_unit(str(source_unit))

            rows_out.append(
                NormalisedRow(
                    row_index=idx,
                    normalized=norm,
                    unit_converted=unit_converted,
                    conversion_factor=conv_factor,
                    notes=notes,
                )
            )
        return rows_out

    @staticmethod
    def _resolve_source_unit(
        *,
        raw_source_unit: Any,
        translated_unit: Any,
        value_mapping: ColumnMapping | None,
    ) -> str | None:
        if isinstance(raw_source_unit, str) and is_known_unit(raw_source_unit):
            return canonical_unit(raw_source_unit)
        if value_mapping and value_mapping.detected_unit:
            detected = canonical_unit(value_mapping.detected_unit)
            target = (
                canonical_unit(value_mapping.target_unit)
                if value_mapping.target_unit
                else None
            )
            if not translated_unit or (target and canonical_unit(str(translated_unit)) == target):
                return detected
        if translated_unit:
            return canonical_unit(str(translated_unit))
        if isinstance(raw_source_unit, str) and raw_source_unit.strip():
            return canonical_unit(raw_source_unit)
        return None

    @staticmethod
    def _resolve_target_unit(
        raw_unit: Any,
        value_mapping: ColumnMapping | None,
        preferred_units: dict[str, str],
    ) -> str | None:
        if value_mapping and value_mapping.target_unit:
            return canonical_unit(value_mapping.target_unit)
        if not raw_unit:
            return None
        canon_src = canonical_unit(str(raw_unit))
        for preferred in preferred_units.values():
            if convert_unit(1.0, canon_src, preferred) is not None:
                return canonical_unit(preferred)
        return canon_src
