"""Deterministic EPA/IEA/IPCC emission factor catalog, ranking, and unit conversion."""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from ge3s_agents.agents.ghg.schemas import EFSelectionRequest, EmissionFactorRecord

_DATA_PATH = Path(__file__).parent / "data" / "emission_factors.json"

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

# Conversion multipliers into canonical EF base units (litre, kwh, m3, kg).
_UNIT_CONVERSIONS: dict[tuple[str, str], float] = {
    ("litre", "litre"): 1.0,
    ("l", "litre"): 1.0,
    ("liter", "litre"): 1.0,
    ("liters", "litre"): 1.0,
    ("litres", "litre"): 1.0,
    ("gallon", "litre"): 3.78541,
    ("gallons", "litre"): 3.78541,
    ("us_gallon", "litre"): 3.78541,
    ("kwh", "kwh"): 1.0,
    ("mwh", "kwh"): 1000.0,
    ("gwh", "kwh"): 1_000_000.0,
    ("m3", "m3"): 1.0,
    ("scm", "m3"): 1.0,
    ("ccf", "m3"): 2.83168,
    ("kg", "kg"): 1.0,
    ("tonne", "kg"): 1000.0,
    ("tonnes", "kg"): 1000.0,
    ("t", "kg"): 1000.0,
    ("lb", "kg"): 0.453592,
}


@dataclass(frozen=True, slots=True)
class CatalogEntry:
    """Loaded catalog record paired with normalized search aliases."""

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


def normalize_region(region: str) -> str:
    cleaned = region.strip().lower()
    return _REGION_ALIASES.get(cleaned, region.strip().upper())


def normalize_unit(unit: str) -> str:
    return unit.strip().lower().replace(" ", "_")


def convert_quantity(quantity: float, from_unit: str, to_unit: str) -> tuple[float, str] | None:
    """Convert activity quantity into the emission factor's native unit."""
    src = normalize_unit(from_unit)
    dst = normalize_unit(to_unit)
    factor = _UNIT_CONVERSIONS.get((src, dst))
    if factor is None:
        return None
    return round(quantity * factor, 4), dst


def calculate_tco2e(
    quantity: float,
    unit: str | None,
    factor: EmissionFactorRecord,
) -> tuple[float | None, float | None, str | None]:
    """Compute emissions in metric tonnes CO2e deterministically."""
    if unit is None:
        norm_qty, norm_unit = quantity, factor.unit
    else:
        converted = convert_quantity(quantity, unit, factor.unit)
        if converted is None:
            return None, None, None
        norm_qty, norm_unit = converted

    tco2e = round((norm_qty * factor.value_kg_co2e_per_unit) / 1000.0, 6)
    return tco2e, norm_qty, norm_unit


@lru_cache(maxsize=1)
def load_catalog() -> tuple[CatalogEntry, ...]:
    """Load immutable reference emission factors from bundled JSON dataset."""
    raw_items: list[dict[str, Any]] = json.loads(_DATA_PATH.read_text(encoding="utf-8"))
    entries: list[CatalogEntry] = []
    for item in raw_items:
        aliases = frozenset(
            a.strip().lower() for a in [item["fuel_type"], *item.get("aliases", [])]
        )
        record = EmissionFactorRecord.model_validate(item)
        entries.append(CatalogEntry(record=record, aliases=aliases))
    return tuple(entries)


def rank_candidates(req: EFSelectionRequest) -> list[CandidateMatch]:
    """Deterministically score catalog entries against fuel, region, year, and source."""
    fuel_q = req.fuel_type.strip().lower()
    desc_q = req.activity_description.strip().lower()
    norm_region = normalize_region(req.region)

    ranked: list[CandidateMatch] = []
    for entry in load_catalog():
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
        if exact_year:
            score += 0.20
        else:
            score += max(0.0, 0.12 - ((year_diff - 1) * 0.04))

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
