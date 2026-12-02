"""Pluggable IPCC scenario and regulatory feed repositories + deterministic roll-ups."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Protocol

from ge3s_agents.agents.climate.schemas import (
    AssetScenarioAssessment,
    IPCCScenario,
    RegulatoryFeedItem,
)

_DEFAULT_SCENARIOS_PATH = Path(__file__).parent / "data" / "ipcc_scenarios.json"
_DEFAULT_FEED_PATH = Path(__file__).parent / "data" / "regulatory_feed.json"


class ClimateScenarioRepository(Protocol):
    """Swappable IPCC scenario data provider."""

    def get_scenario_context(
        self,
        *,
        scenarios: Sequence[IPCCScenario],
        regions: Sequence[str],
    ) -> dict[str, Any]: ...


class JsonClimateScenarioRepository:
    """File-backed IPCC AR6 SSP baselines configurable via GE3S_CLIMATE_SCENARIOS_PATH."""

    def __init__(self, path: str | Path | None = None) -> None:
        self._path = Path(path) if path else _DEFAULT_SCENARIOS_PATH
        self._data: dict[str, Any] | None = None

    def _load(self) -> dict[str, Any]:
        if self._data is None:
            self._data = json.loads(self._path.read_text(encoding="utf-8"))
        return self._data

    def get_scenario_context(
        self,
        *,
        scenarios: Sequence[IPCCScenario],
        regions: Sequence[str],
    ) -> dict[str, Any]:
        data = self._load()
        wanted = set(scenarios)
        selected_scenarios = [
            s for s in data.get("scenarios", []) if s.get("scenario_id") in wanted
        ]
        all_baselines: dict[str, Any] = data.get("regional_hazard_baselines", {})
        region_baselines: dict[str, Any] = {}
        for region in regions:
            key = region.strip().upper()
            region_baselines[region] = all_baselines.get(key, all_baselines.get("GLOBAL", {}))
        return {
            "ipcc_scenarios": selected_scenarios,
            "regional_hazard_baselines": region_baselines,
        }


class RegulatoryFeedRepository(Protocol):
    """Swappable regulatory feed backend (JSON locally, live RSS/API feed service in prod)."""

    def list_items(self, *, jurisdictions: Sequence[str] | None = None) -> list[RegulatoryFeedItem]:
        ...


class JsonRegulatoryFeedRepository:
    """File-backed regulatory monitor feed configurable via GE3S_REGULATORY_FEED_PATH."""

    def __init__(self, path: str | Path | None = None) -> None:
        self._path = Path(path) if path else _DEFAULT_FEED_PATH
        self._cache: tuple[RegulatoryFeedItem, ...] | None = None

    def _load(self) -> tuple[RegulatoryFeedItem, ...]:
        if self._cache is None:
            raw: list[dict[str, Any]] = json.loads(self._path.read_text(encoding="utf-8"))
            self._cache = tuple(RegulatoryFeedItem.model_validate(item) for item in raw)
        return self._cache

    def list_items(
        self,
        *,
        jurisdictions: Sequence[str] | None = None,
    ) -> list[RegulatoryFeedItem]:
        items = list(self._load())
        if not jurisdictions:
            return items
        allowed = {j.strip().upper() for j in jurisdictions}
        return [
            item
            for item in items
            if item.jurisdiction.upper() in allowed or item.jurisdiction.upper() == "GLOBAL"
        ]


def summarize_portfolio_risk(
    assessments: Sequence[AssetScenarioAssessment],
) -> tuple[float, int]:
    """Compute deterministic portfolio average score and high/severe count."""
    if not assessments:
        return 0.0, 0
    avg = round(sum(a.overall_score for a in assessments) / len(assessments), 2)
    high_severe = sum(1 for a in assessments if a.overall_risk_level in ("high", "severe"))
    return avg, high_severe
