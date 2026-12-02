"""Shared deterministic physical unit conversion engine reused across tools."""

from __future__ import annotations

_UNIT_ALIASES: dict[str, str] = {
    "l": "litre",
    "liter": "litre",
    "liters": "litre",
    "litres": "litre",
    "litre": "litre",
    "gal": "gallon",
    "gallon": "gallon",
    "gallons": "gallon",
    "us_gal": "gallon",
    "us_gallon": "gallon",
    "us_gallons": "gallon",
    "kwh": "kwh",
    "kilowatt_hour": "kwh",
    "kilowatt_hours": "kwh",
    "mwh": "mwh",
    "megawatt_hour": "mwh",
    "megawatt_hours": "mwh",
    "gwh": "gwh",
    "gj": "gj",
    "mj": "mj",
    "m3": "m3",
    "cubic_meter": "m3",
    "cubic_meters": "m3",
    "cubic_metre": "m3",
    "cubic_metres": "m3",
    "scm": "m3",
    "ccf": "ccf",
    "kg": "kg",
    "kilogram": "kg",
    "kilograms": "kg",
    "t": "tonne",
    "mt": "tonne",
    "tonne": "tonne",
    "tonnes": "tonne",
    "metric_ton": "tonne",
    "metric_tons": "tonne",
    "lb": "lb",
    "lbs": "lb",
    "pound": "lb",
    "pounds": "lb",
    "tco2e": "tco2e",
    "kgco2e": "kgco2e",
}

# Dimension -> (canonical_unit, factor_to_canonical)
_TO_BASE: dict[str, tuple[str, float]] = {
    # Volume -> litre
    "litre": ("volume", 1.0),
    "gallon": ("volume", 3.78541),
    "m3": ("gas_volume", 1.0),
    "ccf": ("gas_volume", 2.83168),
    # Energy -> kwh
    "kwh": ("energy", 1.0),
    "mwh": ("energy", 1000.0),
    "gwh": ("energy", 1_000_000.0),
    "gj": ("energy", 277.7778),
    "mj": ("energy", 0.277778),
    # Mass -> kg
    "kg": ("mass", 1.0),
    "tonne": ("mass", 1000.0),
    "lb": ("mass", 0.453592),
    # Emissions -> kgco2e
    "kgco2e": ("emissions", 1.0),
    "tco2e": ("emissions", 1000.0),
}


def canonical_unit(unit: str) -> str:
    """Normalize a unit label to its canonical identifier."""
    cleaned = unit.strip().lower().replace("-", "_").replace(" ", "_")
    return _UNIT_ALIASES.get(cleaned, cleaned)


def is_known_unit(unit: str) -> bool:
    """Return True if the unit maps to a supported physical conversion dimension."""
    return canonical_unit(unit) in _TO_BASE


def convert_unit(value: float, from_unit: str, to_unit: str) -> tuple[float, float, str] | None:
    """Convert value between physically compatible units.

    Returns (converted_value, conversion_factor, canonical_target_unit) or None if incompatible.
    """
    src = canonical_unit(from_unit)
    dst = canonical_unit(to_unit)
    if src == dst:
        return round(value, 6), 1.0, dst

    src_spec = _TO_BASE.get(src)
    dst_spec = _TO_BASE.get(dst)
    if src_spec is None or dst_spec is None or src_spec[0] != dst_spec[0]:
        return None

    factor = src_spec[1] / dst_spec[1]
    return round(value * factor, 6), round(factor, 8), dst
