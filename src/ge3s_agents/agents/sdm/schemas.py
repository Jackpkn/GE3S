"""Pydantic schemas for Month 2-3 SDM (Sustainable Data Management) agents."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

DEFAULT_SDM_TARGET_SCHEMA: dict[str, str] = {
    "facility_id": "Unique anonymised site or facility identifier",
    "period": "Reporting period in ISO format (YYYY-MM or YYYY-MM-DD)",
    "kpi_name": "Standardised sustainability KPI identifier in snake_case",
    "value": "Numeric KPI measurement value",
    "unit": "Standardised measurement unit (e.g., kwh, litre, m3, kg, tco2e)",
    "region": "ISO-style region or country code (e.g., UAE, IN, US, EU)",
    "scope": "GHG Protocol scope label if applicable (Scope 1, Scope 2, Scope 3)",
}

DEFAULT_PREFERRED_UNITS: dict[str, str] = {
    "energy": "kwh",
    "volume": "litre",
    "gas_volume": "m3",
    "mass": "kg",
    "emissions": "tco2e",
}

DEFAULT_REQUIRED_FIELDS: list[str] = ["facility_id", "period", "kpi_name", "value", "unit"]
DEFAULT_DEDUPE_KEYS: list[str] = ["facility_id", "period", "kpi_name"]

IssueSeverity = Literal["error", "warning"]
IssueType = Literal[
    "missing_field",
    "duplicate_entry",
    "out_of_range",
    "statistical_outlier",
    "invalid_type",
    "unit_mismatch",
]


class NormalisationRequest(BaseModel):
    """Input payload for the SDM Data Normalisation Agent."""

    records: list[dict[str, Any]] = Field(min_length=1, max_length=500)
    target_schema: dict[str, str] = Field(
        default_factory=lambda: dict(DEFAULT_SDM_TARGET_SCHEMA)
    )
    preferred_units: dict[str, str] = Field(
        default_factory=lambda: dict(DEFAULT_PREFERRED_UNITS)
    )


class ColumnMapping(BaseModel):
    """Semantic mapping from an incoming client column to a canonical SDM field."""

    source_field: str
    target_field: str
    detected_unit: str | None = None
    target_unit: str | None = None
    rationale: str


class NormalisedRow(BaseModel):
    """Single normalised KPI row produced from heterogeneous client input."""

    row_index: int = Field(ge=0)
    normalized: dict[str, Any]
    unit_converted: bool = False
    conversion_factor: float | None = None
    notes: list[str] = Field(default_factory=list)


class NormalisationResponse(BaseModel):
    """Structured normalisation output with mappings, converted rows, and summary."""

    field_mappings: list[ColumnMapping]
    records: list[NormalisedRow]
    unmapped_fields: list[str] = Field(default_factory=list)
    summary: str


class KPIRangeRule(BaseModel):
    """Optional domain bounds and unit policy for a specific KPI."""

    kpi_name: str = Field(min_length=1, max_length=120)
    min_value: float | None = None
    max_value: float | None = None
    allowed_units: list[str] = Field(default_factory=list)


class ValidationRequest(BaseModel):
    """Input payload for the SDM Data Validation Agent."""

    records: list[dict[str, Any]] = Field(min_length=1, max_length=1000)
    required_fields: list[str] = Field(
        default_factory=lambda: list(DEFAULT_REQUIRED_FIELDS)
    )
    dedupe_keys: list[str] = Field(
        default_factory=lambda: list(DEFAULT_DEDUPE_KEYS)
    )
    range_rules: list[KPIRangeRule] = Field(default_factory=list)
    allow_negative_values: bool = False


class ValidationIssue(BaseModel):
    """Single flagged data quality issue with actionable remediation."""

    row_index: int = Field(ge=0)
    severity: IssueSeverity
    issue_type: IssueType
    field: str
    observed_value: Any = None
    explanation: str
    suggested_fix: str


class ValidationResponse(BaseModel):
    """Pre-reporting data quality verdict and itemized remediation issues."""

    total_records: int = Field(ge=0)
    valid_records: int = Field(ge=0)
    flagged_records: int = Field(ge=0)
    ready_for_reporting: bool
    issues: list[ValidationIssue] = Field(default_factory=list)
    executive_summary: str
