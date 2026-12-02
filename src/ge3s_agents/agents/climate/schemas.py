"""Pydantic schemas for Month 3-5 Climate Risk Assessment agents."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

IPCCScenario = Literal["SSP1-1.9", "SSP1-2.6", "SSP2-4.5", "SSP3-7.0", "SSP5-8.5"]
TimeHorizon = Literal[2030, 2050, 2100]
RiskLevel = Literal["low", "moderate", "high", "severe"]
RegulationStatus = Literal["in_force", "phasing_in", "proposed"]


class ClientAsset(BaseModel):
    """Physical or operational client asset evaluated against climate scenarios."""

    asset_id: str = Field(min_length=1, max_length=80)
    asset_type: str = Field(min_length=2, max_length=120)
    region: str = Field(min_length=2, max_length=60)
    coastal: bool = False
    water_intensive: bool = False
    replacement_value_usd: float | None = Field(default=None, ge=0.0)
    annual_tco2e: float | None = Field(default=None, ge=0.0)


class RiskScenarioRequest(BaseModel):
    """Input payload for the Climate Risk Scenario Agent."""

    organization_label: str = Field(default="Client Entity (Anonymised)", max_length=120)
    scenarios: list[IPCCScenario] = Field(
        default_factory=lambda: ["SSP2-4.5", "SSP5-8.5"],
        min_length=1,
    )
    time_horizons: list[TimeHorizon] = Field(default_factory=lambda: [2030, 2050], min_length=1)
    assets: list[ClientAsset] = Field(min_length=1, max_length=100)


class HazardExposure(BaseModel):
    """Hazard-level physical or transition exposure score and adaptation action."""

    hazard: str
    risk_level: RiskLevel
    exposure_score: float = Field(ge=0.0, le=100.0)
    impact_summary: str
    adaptation_measure: str


class AssetScenarioAssessment(BaseModel):
    """Risk exposure breakdown for one asset under a given IPCC scenario and horizon."""

    asset_id: str
    scenario: IPCCScenario
    time_horizon: TimeHorizon
    overall_risk_level: RiskLevel
    overall_score: float = Field(ge=0.0, le=100.0)
    hazard_exposures: list[HazardExposure] = Field(min_length=1)


class RiskScenarioResponse(BaseModel):
    """Portfolio-wide IPCC scenario risk summary with deterministic roll-up metrics."""

    scenarios_evaluated: list[IPCCScenario]
    time_horizons_evaluated: list[TimeHorizon]
    portfolio_avg_score: float = Field(ge=0.0, le=100.0)
    high_or_severe_count: int = Field(ge=0)
    assessments: list[AssetScenarioAssessment]
    executive_summary: str


class RegulatoryFeedItem(BaseModel):
    """Regulatory monitor entry (from pluggable repository or live feed webhook)."""

    regulation_id: str = Field(min_length=2, max_length=80)
    name: str
    jurisdiction: str
    effective_date: str
    status: RegulationStatus = "in_force"
    covered_sectors: list[str] = Field(default_factory=list)
    covered_regions: list[str] = Field(default_factory=list)
    applies_to_exporters_into: list[str] = Field(default_factory=list)
    key_obligations: list[str] = Field(default_factory=list)
    source_url: str | None = None


class ClientRegulatoryProfile(BaseModel):
    """Anonymised client footprint screened against live regulatory feeds."""

    organization_label: str = Field(default="Client Entity (Anonymised)", max_length=120)
    operating_regions: list[str] = Field(min_length=1)
    export_markets: list[str] = Field(default_factory=list)
    industry_sector: str = Field(min_length=2, max_length=120)
    product_categories: list[str] = Field(default_factory=list)
    annual_tco2e: float | None = Field(default=None, ge=0.0)
    listed_entity: bool = False


class RegulatoryRadarRequest(BaseModel):
    """Input payload for the Climate Regulatory Radar Agent."""

    client_profile: ClientRegulatoryProfile
    jurisdictions: list[str] | None = None
    extra_feed_items: list[RegulatoryFeedItem] = Field(default_factory=list)


class RegulatoryExposureFlag(BaseModel):
    """Assessed regulatory exposure entry grounded in a monitored feed item."""

    regulation_id: str
    regulation_name: str
    jurisdiction: str
    effective_date: str
    applicable: bool
    exposure_level: RiskLevel
    triggers: list[str] = Field(default_factory=list)
    impact_rationale: str
    recommended_actions: list[str] = Field(default_factory=list)


class RegulatoryRadarResponse(BaseModel):
    """Automated regulatory radar report with deterministic exposure tallies."""

    total_regulations_monitored: int = Field(ge=0)
    flagged_exposure_count: int = Field(ge=0)
    high_or_severe_count: int = Field(ge=0)
    exposures: list[RegulatoryExposureFlag]
    executive_summary: str
