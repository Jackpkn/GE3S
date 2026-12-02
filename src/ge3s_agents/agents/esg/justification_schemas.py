"""Pydantic schemas for Agent #8: ESG Scoring Justification Agent."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from ge3s_agents.agents.esg.schemas import ESGPillar


class EvidenceItem(BaseModel):
    """Anonymised client evidence artifact supporting an ESG score."""

    evidence_id: str = Field(min_length=1, max_length=80)
    document_name: str = Field(min_length=2, max_length=160)
    excerpt: str = Field(min_length=5, max_length=2000)
    verified: bool = True
    metric_values: dict[str, Any] = Field(default_factory=dict)


class ESGScoreInput(BaseModel):
    """Single ESG score criterion paired with submitted client evidence."""

    criterion_id: str = Field(min_length=1, max_length=80)
    pillar: ESGPillar
    criterion_name: str = Field(min_length=2, max_length=160)
    score: float = Field(ge=0.0, le=100.0)
    max_score: float = Field(default=100.0, gt=0.0)
    weight_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    evidence: list[EvidenceItem] = Field(default_factory=list)


class ScoringJustificationRequest(BaseModel):
    """Input payload for the ESG Scoring Justification Agent."""

    organization_label: str = Field(default="Client Entity (Anonymised)", max_length=120)
    reporting_year: int = Field(ge=2015, le=2030)
    rating_methodology: str = Field(default="GE3S Composite ESG Rating", max_length=160)
    scores: list[ESGScoreInput] = Field(min_length=1, max_length=50)


class ScoreJustificationItem(BaseModel):
    """Evidence-backed rationale drafted for one ESG score criterion."""

    criterion_id: str
    pillar: ESGPillar
    criterion_name: str
    score: float
    max_score: float
    cited_evidence_ids: list[str] = Field(default_factory=list)
    strengths: list[str] = Field(default_factory=list)
    weaknesses: list[str] = Field(default_factory=list)
    rationale: str
    improvement_lever: str


class ScoringJustificationResponse(BaseModel):
    """Auditable ESG score rationales with deterministic roll-ups and evidence verification."""

    reporting_year: int
    weighted_overall_score: float = Field(ge=0.0, le=100.0)
    pillar_averages: dict[str, float]
    justifications: list[ScoreJustificationItem]
    evidence_grounding_verified: bool
    unverified_evidence_ids: list[str] = Field(default_factory=list)
    executive_summary: str
