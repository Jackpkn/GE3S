"""Deterministic structural, deduplication, range, and outlier checks for SDM KPIs."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from statistics import median
from typing import Any

from ge3s_agents.agents.sdm.schemas import IssueSeverity, IssueType, KPIRangeRule, ValidationRequest
from ge3s_agents.core.units import canonical_unit


@dataclass(frozen=True, slots=True)
class RawFinding:
    """Factual deterministic issue passed to the LLM for contextual remediation."""

    finding_id: int
    row_index: int
    severity: IssueSeverity
    issue_type: IssueType
    field: str
    observed_value: Any
    constraint: dict[str, Any]


def _is_missing(value: Any) -> bool:
    if value is None:
        return True
    return isinstance(value, str) and not value.strip()


def _parse_number(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.replace(",", "").strip())
        except ValueError:
            return None
    return None


def detect_findings(req: ValidationRequest) -> list[RawFinding]:
    """Run deterministic missing, duplicate, type, range, unit, and outlier checks."""
    findings: list[RawFinding] = []
    rules_by_kpi: dict[str, KPIRangeRule] = {r.kpi_name.lower(): r for r in req.range_rules}
    seen_keys: dict[tuple[Any, ...], int] = {}
    series_by_group: dict[tuple[str, str], list[tuple[int, float]]] = defaultdict(list)

    def add(
        *,
        row_index: int,
        severity: IssueSeverity,
        issue_type: IssueType,
        field: str,
        observed_value: Any,
        constraint: dict[str, Any],
    ) -> None:
        findings.append(
            RawFinding(
                finding_id=len(findings),
                row_index=row_index,
                severity=severity,
                issue_type=issue_type,
                field=field,
                observed_value=observed_value,
                constraint=constraint,
            )
        )

    for idx, row in enumerate(req.records):
        for req_field in req.required_fields:
            if req_field not in row or _is_missing(row.get(req_field)):
                add(
                    row_index=idx,
                    severity="error",
                    issue_type="missing_field",
                    field=req_field,
                    observed_value=row.get(req_field),
                    constraint={"required": True},
                )

        if req.dedupe_keys and all(not _is_missing(row.get(k)) for k in req.dedupe_keys):
            key = tuple(str(row[k]).strip().lower() for k in req.dedupe_keys)
            if key in seen_keys:
                add(
                    row_index=idx,
                    severity="error",
                    issue_type="duplicate_entry",
                    field=",".join(req.dedupe_keys),
                    observed_value=list(key),
                    constraint={"first_seen_row_index": seen_keys[key]},
                )
            else:
                seen_keys[key] = idx

        raw_val = row.get("value")
        if not _is_missing(raw_val):
            numeric = _parse_number(raw_val)
            if numeric is None:
                add(
                    row_index=idx,
                    severity="error",
                    issue_type="invalid_type",
                    field="value",
                    observed_value=raw_val,
                    constraint={"expected_type": "numeric"},
                )
                continue

            if not req.allow_negative_values and numeric < 0:
                add(
                    row_index=idx,
                    severity="error",
                    issue_type="out_of_range",
                    field="value",
                    observed_value=numeric,
                    constraint={"min_value": 0.0},
                )

            kpi_name = str(row.get("kpi_name", "")).strip().lower()
            unit_norm = canonical_unit(str(row.get("unit", ""))) if row.get("unit") else ""
            rule = rules_by_kpi.get(kpi_name)
            if rule is not None:
                if rule.min_value is not None and numeric < rule.min_value:
                    add(
                        row_index=idx,
                        severity="error",
                        issue_type="out_of_range",
                        field="value",
                        observed_value=numeric,
                        constraint={"min_value": rule.min_value, "kpi_name": rule.kpi_name},
                    )
                if rule.max_value is not None and numeric > rule.max_value:
                    add(
                        row_index=idx,
                        severity="error",
                        issue_type="out_of_range",
                        field="value",
                        observed_value=numeric,
                        constraint={"max_value": rule.max_value, "kpi_name": rule.kpi_name},
                    )
                if rule.allowed_units and unit_norm:
                    allowed = {canonical_unit(u) for u in rule.allowed_units}
                    if unit_norm not in allowed:
                        add(
                            row_index=idx,
                            severity="error",
                            issue_type="unit_mismatch",
                            field="unit",
                            observed_value=row.get("unit"),
                            constraint={"allowed_units": sorted(allowed)},
                        )

            if kpi_name and numeric >= 0:
                series_by_group[(kpi_name, unit_norm)].append((idx, numeric))

    # Modified Z-score (MAD) statistical outlier detection per (kpi_name, unit)
    for (kpi_name, unit_norm), points in series_by_group.items():
        if len(points) < 4:
            continue
        values = [v for _, v in points]
        med = median(values)
        abs_devs = [abs(v - med) for v in values]
        mad = median(abs_devs)
        if mad == 0:
            continue
        for idx, val in points:
            mod_z = 0.6745 * (val - med) / mad
            if abs(mod_z) > 3.5:
                add(
                    row_index=idx,
                    severity="warning",
                    issue_type="statistical_outlier",
                    field="value",
                    observed_value=val,
                    constraint={
                        "kpi_name": kpi_name,
                        "unit": unit_norm,
                        "group_median": round(med, 4),
                        "modified_z_score": round(mod_z, 2),
                    },
                )

    return findings
