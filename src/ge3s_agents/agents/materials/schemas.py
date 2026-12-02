"""Pydantic schemas for Month 5-8 Sustainable Materials & Supply Chain agents."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

SupplierRiskTier = Literal["low", "moderate", "high", "critical"]


class SupplierRecord(BaseModel):
    """Anonymised supplier profile submitted for sustainability screening."""

    supplier_id: str = Field(min_length=1, max_length=80)
    supplier_label: str = Field(min_length=2, max_length=160)
    country: str = Field(min_length=2, max_length=60)
    spend_category: str = Field(min_length=2, max_length=120)
    annual_spend_usd: float | None = Field(default=None, ge=0.0)
    certifications: list[str] = Field(default_factory=list)
    expired_certifications: list[str] = Field(default_factory=list)
    emissions_intensity_kg_co2e_per_usd: float | None = Field(default=None, ge=0.0)
    safety_incidents_12m: int = Field(default=0, ge=0)
    regulatory_sanctions: list[str] = Field(default_factory=list)
    deforestation_or_forced_labor_alert: bool = False
    notes: str | None = Field(default=None, max_length=1000)


class ScreeningCriteria(BaseModel):
    """Configurable sustainability screening policy applied to suppliers."""

    required_certifications: list[str] = Field(default_factory=lambda: ["ISO 14001"])
    max_emissions_intensity_kg_co2e_per_usd: float | None = Field(default=1.5, gt=0.0)
    max_safety_incidents_12m: int = Field(default=2, ge=0)
    zero_tolerance_sanctions: bool = True


class SupplierScreeningRequest(BaseModel):
    """Input payload for Agent #9: Supplier Screening Agent."""

    organization_label: str = Field(default="Client Entity (Anonymised)", max_length=120)
    criteria: ScreeningCriteria = Field(default_factory=ScreeningCriteria)
    suppliers: list[SupplierRecord] = Field(min_length=1, max_length=100)


class SupplierScreeningResult(BaseModel):
    """Risk verdict and due-diligence plan for one screened supplier."""

    supplier_id: str
    supplier_label: str
    risk_tier: SupplierRiskTier
    risk_score: float = Field(ge=0.0, le=100.0)
    flag_for_review: bool
    triggered_criteria: list[str] = Field(default_factory=list)
    rationale: str
    due_diligence_actions: list[str] = Field(default_factory=list)


class SupplierScreeningResponse(BaseModel):
    """Portfolio supplier screening verdict with deterministic review counts."""

    total_suppliers: int = Field(ge=0)
    flagged_for_review_count: int = Field(ge=0)
    high_or_critical_count: int = Field(ge=0)
    results: list[SupplierScreeningResult]
    executive_summary: str


class MaterialAlternativeRecord(BaseModel):
    """Authoritative lower-carbon or responsibly sourced material catalog entry."""

    material_id: str
    spend_category: str
    baseline_material: str
    alternative_name: str
    baseline_kg_co2e_per_kg: float = Field(gt=0.0)
    alternative_kg_co2e_per_kg: float = Field(ge=0.0)
    certifications: list[str] = Field(default_factory=list)
    cost_delta_pct_min: float
    cost_delta_pct_max: float
    availability_regions: list[str] = Field(default_factory=list)
    tradeoffs: str


class SubstitutionRequest(BaseModel):
    """Input payload for Agent #10: Material Substitution Recommender."""

    spend_category: str = Field(min_length=2, max_length=120)
    current_material: str = Field(min_length=2, max_length=160)
    region: str = Field(default="GLOBAL", min_length=2, max_length=60)
    annual_spend_usd: float | None = Field(default=None, gt=0.0)
    annual_mass_tonnes: float | None = Field(default=None, gt=0.0)
    max_cost_premium_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    required_certifications: list[str] = Field(default_factory=list)
    top_k: int = Field(default=3, ge=1, le=5)


class MaterialRecommendation(BaseModel):
    """Ranked lower-carbon material alternative with deterministic impact math."""

    rank: int = Field(ge=1)
    material_id: str
    alternative_name: str
    baseline_kg_co2e_per_kg: float
    alternative_kg_co2e_per_kg: float
    co2e_reduction_pct: float
    estimated_annual_tco2e_saved: float | None = None
    estimated_cost_delta_pct_range: tuple[float, float]
    estimated_annual_cost_impact_usd_range: tuple[float, float] | None = None
    certifications: list[str] = Field(default_factory=list)
    adoption_rationale: str
    implementation_steps: list[str] = Field(default_factory=list)


class SubstitutionResponse(BaseModel):
    """Spend-category material substitution report grounded in verified catalog factors."""

    spend_category: str
    current_material: str
    recommendations: list[MaterialRecommendation]
    executive_summary: str
