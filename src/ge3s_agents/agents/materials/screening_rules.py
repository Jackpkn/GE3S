"""Deterministic objective sustainability pre-screening signals for suppliers."""

from __future__ import annotations

from dataclasses import dataclass

from ge3s_agents.agents.materials.schemas import ScreeningCriteria, SupplierRecord


@dataclass(frozen=True, slots=True)
class SupplierPreScreen:
    """Objective threshold triggers computed deterministically prior to LLM review."""

    supplier_id: str
    triggers: tuple[str, ...]
    must_flag_for_review: bool
    baseline_risk_floor: float


def evaluate_supplier_rules(
    supplier: SupplierRecord,
    criteria: ScreeningCriteria,
) -> SupplierPreScreen:
    """Evaluate objective certification, sanction, safety, and carbon-intensity rules."""
    triggers: list[str] = []
    risk_floor = 10.0

    held = {c.strip().lower() for c in supplier.certifications}
    for req_cert in criteria.required_certifications:
        if req_cert.strip().lower() not in held:
            triggers.append(f"missing_certification:{req_cert}")
            risk_floor += 20.0

    if supplier.expired_certifications:
        triggers.append(f"expired_certifications:{','.join(supplier.expired_certifications)}")
        risk_floor += 15.0

    if criteria.zero_tolerance_sanctions and supplier.regulatory_sanctions:
        triggers.append(f"regulatory_sanctions:{len(supplier.regulatory_sanctions)}")
        risk_floor += 40.0

    if supplier.deforestation_or_forced_labor_alert:
        triggers.append("deforestation_or_forced_labor_alert")
        risk_floor += 45.0

    if supplier.safety_incidents_12m > criteria.max_safety_incidents_12m:
        triggers.append(
            f"safety_incidents_exceeded:{supplier.safety_incidents_12m}"
            f">{criteria.max_safety_incidents_12m}"
        )
        risk_floor += 25.0

    max_ci = criteria.max_emissions_intensity_kg_co2e_per_usd
    if (
        max_ci is not None
        and supplier.emissions_intensity_kg_co2e_per_usd is not None
        and supplier.emissions_intensity_kg_co2e_per_usd > max_ci
    ):
        triggers.append(
            f"high_emissions_intensity:{supplier.emissions_intensity_kg_co2e_per_usd}>{max_ci}"
        )
        risk_floor += 20.0

    clamped_floor = min(round(risk_floor, 1), 95.0)
    must_flag = (
        supplier.deforestation_or_forced_labor_alert
        or (criteria.zero_tolerance_sanctions and bool(supplier.regulatory_sanctions))
        or clamped_floor >= 50.0
    )

    return SupplierPreScreen(
        supplier_id=supplier.supplier_id,
        triggers=tuple(triggers),
        must_flag_for_review=must_flag,
        baseline_risk_floor=clamped_floor,
    )
