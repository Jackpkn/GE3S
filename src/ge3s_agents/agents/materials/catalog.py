"""Pluggable sustainable material alternatives catalog and deterministic savings math."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Protocol

from ge3s_agents.agents.materials.schemas import MaterialAlternativeRecord

_DEFAULT_MATERIALS_PATH = Path(__file__).parent / "data" / "material_alternatives.json"


class MaterialCatalogRepository(Protocol):
    """Swappable lower-carbon material database (JSON seed locally, SDM/LCA DB in prod)."""

    def list_all(self) -> tuple[MaterialAlternativeRecord, ...]: ...

    def list_by_category(self, spend_category: str) -> list[MaterialAlternativeRecord]: ...


class JsonMaterialCatalogRepository:
    """File-backed material catalog configurable via GE3S_MATERIALS_CATALOG_PATH."""

    def __init__(self, path: str | Path | None = None) -> None:
        self._path = Path(path) if path else _DEFAULT_MATERIALS_PATH
        self._cache: tuple[MaterialAlternativeRecord, ...] | None = None

    def list_all(self) -> tuple[MaterialAlternativeRecord, ...]:
        if self._cache is None:
            raw: list[dict[str, Any]] = json.loads(self._path.read_text(encoding="utf-8"))
            self._cache = tuple(MaterialAlternativeRecord.model_validate(item) for item in raw)
        return self._cache

    def list_by_category(self, spend_category: str) -> list[MaterialAlternativeRecord]:
        norm = spend_category.strip().lower().replace(" ", "_")
        exact = [m for m in self.list_all() if m.spend_category.lower() == norm]
        if exact:
            return exact
        tokens = {tok for tok in norm.split("_") if len(tok) > 2}
        return [
            m
            for m in self.list_all()
            if any(
                tok in m.spend_category.lower() or tok in m.baseline_material.lower()
                for tok in tokens
            )
        ]


def calculate_substitution_impact(
    material: MaterialAlternativeRecord,
    *,
    annual_mass_tonnes: float | None = None,
    annual_spend_usd: float | None = None,
) -> tuple[float, float | None, tuple[float, float] | None]:
    """Deterministically compute CO2e % reduction, annual tCO2e saved, and USD cost impact."""
    reduction_pct = round(
        (
            (material.baseline_kg_co2e_per_kg - material.alternative_kg_co2e_per_kg)
            / material.baseline_kg_co2e_per_kg
        )
        * 100.0,
        2,
    )

    tco2e_saved: float | None = None
    if annual_mass_tonnes is not None:
        # kg CO2e / kg == tCO2e / tonne numerically
        delta_per_tonne = material.baseline_kg_co2e_per_kg - material.alternative_kg_co2e_per_kg
        tco2e_saved = round(annual_mass_tonnes * delta_per_tonne, 4)

    cost_impact: tuple[float, float] | None = None
    if annual_spend_usd is not None:
        low_usd = round(annual_spend_usd * (material.cost_delta_pct_min / 100.0), 2)
        high_usd = round(annual_spend_usd * (material.cost_delta_pct_max / 100.0), 2)
        cost_impact = (low_usd, high_usd)

    return reduction_pct, tco2e_saved, cost_impact
