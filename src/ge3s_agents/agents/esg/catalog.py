"""Pluggable GRI/SASB/ESRS disclosure repository and deterministic readiness scoring."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Protocol

from ge3s_agents.agents.esg.schemas import (
    DisclosureRequirement,
    ESGFramework,
    ESGPillar,
    FrameworkScore,
    RequirementGapItem,
)

_DEFAULT_FRAMEWORKS_PATH = Path(__file__).parent / "data" / "frameworks.json"


class ESGFrameworkRepository(Protocol):
    """Swappable ESG standards repository (JSON seed locally, GE3S standards DB in prod)."""

    def list_requirements(
        self,
        *,
        frameworks: Sequence[ESGFramework],
        pillars: Sequence[ESGPillar] | None = None,
    ) -> list[DisclosureRequirement]: ...


class JsonESGFrameworkRepository:
    """File-backed ESG framework catalog configurable via GE3S_ESG_FRAMEWORK_PATH."""

    def __init__(self, path: str | Path | None = None) -> None:
        self._path = Path(path) if path else _DEFAULT_FRAMEWORKS_PATH
        self._cache: tuple[DisclosureRequirement, ...] | None = None

    def _load(self) -> tuple[DisclosureRequirement, ...]:
        if self._cache is None:
            raw: list[dict[str, Any]] = json.loads(self._path.read_text(encoding="utf-8"))
            self._cache = tuple(DisclosureRequirement.model_validate(item) for item in raw)
        return self._cache

    def list_requirements(
        self,
        *,
        frameworks: Sequence[ESGFramework],
        pillars: Sequence[ESGPillar] | None = None,
    ) -> list[DisclosureRequirement]:
        fw_set = set(frameworks)
        pillar_set = set(pillars) if pillars else None
        return [
            req
            for req in self._load()
            if req.framework in fw_set and (pillar_set is None or req.pillar in pillar_set)
        ]


def compute_framework_scores(
    items: Sequence[RequirementGapItem],
    frameworks: Sequence[ESGFramework],
) -> tuple[float, list[FrameworkScore]]:
    """Deterministically compute compliance counts and readiness % per framework."""
    scores: list[FrameworkScore] = []
    for fw in dict.fromkeys(frameworks):
        fw_items = [item for item in items if item.framework == fw]
        total = len(fw_items)
        compliant = sum(1 for item in fw_items if item.status == "compliant")
        partial = sum(1 for item in fw_items if item.status == "partial")
        missing = sum(1 for item in fw_items if item.status == "missing")
        pct = round(((compliant + (0.5 * partial)) / total) * 100.0, 2) if total else 0.0
        scores.append(
            FrameworkScore(
                framework=fw,
                total_requirements=total,
                compliant_count=compliant,
                partial_count=partial,
                missing_count=missing,
                readiness_score_pct=pct,
            )
        )

    total_all = len(items)
    if total_all == 0:
        return 0.0, scores
    comp_all = sum(1 for item in items if item.status == "compliant")
    part_all = sum(1 for item in items if item.status == "partial")
    overall = round(((comp_all + (0.5 * part_all)) / total_all) * 100.0, 2)
    return overall, scores
