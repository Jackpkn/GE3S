"""Pydantic schemas for Month 3-4 ESG Rating & Scoring agents."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

ESGFramework = Literal["GRI", "SASB", "ESRS"]
ESGPillar = Literal["Environmental", "Social", "Governance"]
ComplianceStatus = Literal["compliant", "partial", "missing"]
GapPriority = Literal["critical", "high", "medium", "low"]


class DisclosureRequirement(BaseModel):
    """Authoritative disclosure requirement from GRI, SASB, or ESRS."""

    requirement_id: str
    framework: ESGFramework
    code: str
    pillar: ESGPillar
    title: str
    mandatory: bool
    required_elements: list[str]
    reference: str


class ClientDisclosureResponse(BaseModel):
    """Anonymised client ESG disclosure entry submitted for benchmarking."""

    topic: str = Field(min_length=2, max_length=160)
    response_text: str = Field(min_length=5, max_length=4000)
    disclosure_code_hint: str | None = Field(default=None, max_length=60)
    evidence_refs: list[str] = Field(default_factory=list)
    metrics: dict[str, Any] = Field(default_factory=dict)


class GapAnalysisRequest(BaseModel):
    """Input payload for the ESG Gap Analysis Agent."""

    organization_label: str = Field(default="Client Entity (Anonymised)", max_length=120)
    reporting_year: int = Field(ge=2015, le=2030)
    industry_sector: str = Field(default="General Corporate", max_length=120)
    frameworks: list[ESGFramework] = Field(min_length=1, max_length=3)
    pillars: list[ESGPillar] | None = None
    client_responses: list[ClientDisclosureResponse] = Field(min_length=1, max_length=200)


class RequirementGapItem(BaseModel):
    """Audited compliance verdict and remediation plan for one disclosure requirement."""

    requirement_id: str
    framework: ESGFramework
    code: str
    pillar: ESGPillar
    title: str
    mandatory: bool
    status: ComplianceStatus
    priority: GapPriority
    matched_topics: list[str] = Field(default_factory=list)
    missing_elements: list[str] = Field(default_factory=list)
    rationale: str
    recommended_action: str


class FrameworkScore(BaseModel):
    """Deterministic readiness roll-up per ESG reporting framework."""

    framework: ESGFramework
    total_requirements: int = Field(ge=0)
    compliant_count: int = Field(ge=0)
    partial_count: int = Field(ge=0)
    missing_count: int = Field(ge=0)
    readiness_score_pct: float = Field(ge=0.0, le=100.0)


class GapAnalysisResponse(BaseModel):
    """Structured GRI/SASB/ESRS gap report with deterministic readiness scoring."""

    reporting_year: int
    frameworks_evaluated: list[ESGFramework]
    overall_readiness_pct: float = Field(ge=0.0, le=100.0)
    framework_scores: list[FrameworkScore]
    gaps: list[RequirementGapItem]
    executive_summary: str
