"""Pluggable EPA/IEA/IPCC emission factor repository, ranking, and emissions math."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from ge3s_agents.agents.ghg.schemas import EFSelectionRequest, EmissionFactorRecord
from ge3s_agents.core.units import convert_unit

_DEFAULT_DATA_PATH = Path(__file__).parent / "data" / "emission_factors.json"

_REGION_ALIASES: dict[str, str] = {
    "united arab emirates": "UAE",
    "dubai": "UAE",
    "abu dhabi": "UAE",
    "ae": "UAE",
    "uae": "UAE",
    "india": "IN",
    "in": "IN",
    "usa": "US",
    "united states": "US",
    "us": "US",
    "europe": "EU",
    "european union": "EU",
    "eu": "EU",
    "global": "GLOBAL",
    "world": "GLOBAL",
}


@dataclass(frozen=True, slots=True)
class CatalogEntry:
    """Loaded emission factor record paired with normalized lookup aliases."""

    record: EmissionFactorRecord
    aliases: frozenset[str]


@dataclass(frozen=True, slots=True)
class CandidateMatch:
    """Ranked candidate returned by deterministic catalog scoring."""

    record: EmissionFactorRecord
    score: float
    exact_fuel: bool
    exact_region: bool
    exact_year: bool


class EmissionFactorRepository(Protocol):
    """Swappable catalog backend (JSON seed locally, GE3S SDM data lake in prod)."""

    def list_entries(self) -> tuple[CatalogEntry, ...]: ...


class JsonEmissionFactorRepository:
    """File-backed emission factor repository configurable via GE3S_EF_CATALOG_PATH."""

    def __init__(self, path: str | Path | None = None) -> None:
        self._path = Path(path) if path else _DEFAULT_DATA_PATH
        self._entries: tuple[CatalogEntry, ...] | None = None

    def list_entries(self) -> tuple[CatalogEntry, ...]:
        if self._entries is None:
            raw_items: list[dict[str, Any]] = json.loads(self._path.read_text(encoding="utf-8"))
            loaded: list[CatalogEntry] = []
            for item in raw_items:
                aliases = frozenset(
                    a.strip().lower() for a in [item["fuel_type"], *item.get("aliases", [])]
                )
                loaded.append(
                    CatalogEntry(record=EmissionFactorRecord.model_validate(item), aliases=aliases)
                )
            self._entries = tuple(loaded)
        return self._entries


def normalize_region(region: str) -> str:
    cleaned = region.strip().lower()
    return _REGION_ALIASES.get(cleaned, region.strip().upper())


def calculate_tco2e(
    quantity: float,
    unit: str | None,
    factor: EmissionFactorRecord,
) -> tuple[float | None, float | None, str | None]:
    """Compute emissions in metric tonnes CO2e using shared physical unit conversion."""
    if unit is None:
        norm_qty, norm_unit = quantity, factor.unit
    else:
        converted = convert_unit(quantity, unit, factor.unit)
        if converted is None:
            return None, None, None
        norm_qty, _factor, norm_unit = converted

    tco2e = round((norm_qty * factor.value_kg_co2e_per_unit) / 1000.0, 6)
    return tco2e, round(norm_qty, 4), norm_unit


def rank_candidates(
    req: EFSelectionRequest,
    repository: EmissionFactorRepository,
) -> list[CandidateMatch]:
    """Deterministically score catalog entries against fuel, region, year, and source."""
    fuel_q = req.fuel_type.strip().lower()
    desc_q = req.activity_description.strip().lower()
    norm_region = normalize_region(req.region)

    ranked: list[CandidateMatch] = []
    for entry in repository.list_entries():
        rec = entry.record
        exact_fuel = fuel_q in entry.aliases or fuel_q.replace(" ", "_") == rec.fuel_type
        alias_hit = any(alias in fuel_q or alias in desc_q for alias in entry.aliases)
        if not exact_fuel and not alias_hit:
            continue

        score = 0.40 if exact_fuel else 0.22
        exact_region = rec.region == norm_region
        if exact_region:
            score += 0.25
        elif rec.region == "GLOBAL":
            score += 0.10

        year_diff = abs(rec.year - req.year)
        exact_year = year_diff == 0
        score += 0.20 if exact_year else max(0.0, 0.12 - ((year_diff - 1) * 0.04))

        if req.preferred_source and rec.source == req.preferred_source:
            score += 0.10
        if req.scope_hint and rec.scope == req.scope_hint:
            score += 0.05

        ranked.append(
            CandidateMatch(
                record=rec,
                score=round(score, 4),
                exact_fuel=exact_fuel,
                exact_region=exact_region,
                exact_year=exact_year,
            )
        )

    ranked.sort(key=lambda c: (-c.score, abs(c.record.year - req.year), c.record.ef_id))
    return ranked
