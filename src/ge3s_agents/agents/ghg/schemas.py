"""Pydantic input/output schemas for GHG Accounting agents."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

EFSource = Literal["EPA", "IEA", "IPCC"]
GHGScope = Literal["Scope 1", "Scope 2", "Scope 3"]
MatchMethod = Literal[
    "deterministic_exact",
    "deterministic_regional_fallback",
    "llm_disambiguated",
]

DEFAULT_NARRATIVE_SECTIONS = [
    "executive_summary",
    "scope_1_analysis",
    "scope_2_analysis",
    "scope_3_and_hotspots",
    "reduction_recommendations",
]


class EmissionFactorRecord(BaseModel):
    """Verified emission factor entry from an authoritative registry."""

    ef_id: str
    source: EFSource
    fuel_type: str
    scope: GHGScope
    region: str
    year: int
    value_kg_co2e_per_unit: float = Field(gt=0.0)
    unit: str
    citation: str


class EFSelectionRequest(BaseModel):
    """Input payload for the Emission Factor Selector agent."""

    activity_description: str = Field(min_length=2, max_length=500)
    fuel_type: str = Field(min_length=1, max_length=120)
    region: str = Field(default="GLOBAL", min_length=2, max_length=60)
    year: int = Field(default=2024, ge=2015, le=2030)
    quantity: float | None = Field(default=None, gt=0.0)
    unit: str | None = Field(default=None, max_length=40)
    preferred_source: EFSource | None = None
    scope_hint: GHGScope | None = None


class EFSelectionResponse(BaseModel):
    """Auditable emission factor selection with deterministic tCO2e calculation."""

    matched_factor: EmissionFactorRecord
    match_method: MatchMethod
    confidence: float = Field(ge=0.0, le=1.0)
    normalized_quantity: float | None = None
    normalized_unit: str | None = None
    calculated_tco2e: float | None = None
    rationale: str
    alternatives: list[EmissionFactorRecord] = Field(default_factory=list)


class ScopeBreakdown(BaseModel):
    """Granular category emission line item from the GE3S GHG tool."""

    category: str = Field(min_length=1, max_length=160)
    scope: GHGScope
    tco2e: float = Field(ge=0.0)
    yoy_change_pct: float | None = None


class ReportNarrativeRequest(BaseModel):
    """Structured emissions payload for the Report Narrative Agent."""

    organization_label: str = Field(default="Client Entity (Anonymised)", max_length=120)
    reporting_year: int = Field(ge=2015, le=2030)
    base_year: int | None = Field(default=None, ge=2000, le=2030)
    methodology: str = Field(default="GHG Protocol Corporate Standard", max_length=160)
    scope_1_tco2e: float = Field(ge=0.0)
    scope_2_tco2e: float = Field(ge=0.0)
    scope_3_tco2e: float = Field(default=0.0, ge=0.0)
    prior_year_total_tco2e: float | None = Field(default=None, gt=0.0)
    target_reduction_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    breakdowns: list[ScopeBreakdown] = Field(default_factory=list)
    audience: Literal["executive", "regulatory", "technical"] = "executive"
    sections: list[str] = Field(default_factory=lambda: list(DEFAULT_NARRATIVE_SECTIONS))


class NarrativeSection(BaseModel):
    """Single written commentary section grounded in input metrics."""

    section_id: str
    title: str
    commentary: str
    cited_figures: list[str] = Field(default_factory=list)


class ReportNarrativeResponse(BaseModel):
    """Section-by-section GHG commentary with numeric grounding audit."""

    reporting_year: int
    total_tco2e: float
    scope_1_share_pct: float
    scope_2_share_pct: float
    scope_3_share_pct: float
    yoy_change_pct: float | None = None
    sections: list[NarrativeSection]
    grounding_verified: bool
    ungrounded_numbers: list[str] = Field(default_factory=list)
