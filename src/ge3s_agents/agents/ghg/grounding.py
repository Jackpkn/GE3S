"""Deterministic numeric grounding verifier shared by agents and evals."""

from __future__ import annotations

import re

from ge3s_agents.agents.ghg.schemas import NarrativeSection, ReportNarrativeRequest

_NUMBER_RE = re.compile(
    r"(?<![A-Za-z0-9_])(\d{1,3}(?:,\d{3})*(?:\.\d+)?|\d+\.\d+)(%?)(?![A-Za-z0-9_])"
)
_IGNORE_INTEGERS = frozenset({1, 2, 3, 100})  # Scope 1/2/3 labels & 100% references


def build_allowed_numbers(
    req: ReportNarrativeRequest,
    *,
    total_tco2e: float,
    scope_shares: tuple[float, float, float],
    yoy_change_pct: float | None,
) -> list[float]:
    """Assemble every numeric value traceable to the structured GHG input payload."""
    allowed: list[float] = [
        float(req.reporting_year),
        req.scope_1_tco2e,
        req.scope_2_tco2e,
        req.scope_3_tco2e,
        total_tco2e,
        *scope_shares,
    ]
    if req.base_year is not None:
        allowed.append(float(req.base_year))
    if req.prior_year_total_tco2e is not None:
        allowed.append(req.prior_year_total_tco2e)
        allowed.append(abs(total_tco2e - req.prior_year_total_tco2e))
    if req.target_reduction_pct is not None:
        allowed.append(req.target_reduction_pct)
    if yoy_change_pct is not None:
        allowed.append(abs(yoy_change_pct))

    scope_totals = {
        "Scope 1": req.scope_1_tco2e,
        "Scope 2": req.scope_2_tco2e,
        "Scope 3": req.scope_3_tco2e,
    }
    for item in req.breakdowns:
        allowed.append(item.tco2e)
        if total_tco2e > 0:
            allowed.append(round((item.tco2e / total_tco2e) * 100.0, 2))
        scope_total = scope_totals.get(item.scope, 0.0)
        if scope_total > 0:
            allowed.append(round((item.tco2e / scope_total) * 100.0, 2))
            if scope_total >= item.tco2e:
                allowed.append(round(scope_total - item.tco2e, 4))
        if item.yoy_change_pct is not None:
            allowed.append(abs(item.yoy_change_pct))

    return allowed


def _matches_any(value: float, allowed: list[float], *, rel_tol: float = 0.015) -> bool:
    for ref in allowed:
        abs_tol = max(0.15, abs(ref) * rel_tol)
        if abs(value - ref) <= abs_tol:
            return True
    return False


def verify_numeric_grounding(
    sections: list[NarrativeSection],
    allowed_numbers: list[float],
) -> tuple[bool, list[str]]:
    """Flag numeric values in generated prose that cannot be traced to input data."""
    ungrounded: list[str] = []
    seen: set[str] = set()

    for section in sections:
        for match in _NUMBER_RE.finditer(section.commentary):
            raw_token = match.group(0)
            numeric_str = match.group(1).replace(",", "")
            try:
                value = float(numeric_str)
            except ValueError:
                continue

            if value.is_integer() and int(value) in _IGNORE_INTEGERS and not match.group(2):
                continue

            if not _matches_any(value, allowed_numbers) and raw_token not in seen:
                seen.add(raw_token)
                ungrounded.append(raw_token)

    return len(ungrounded) == 0, ungrounded
