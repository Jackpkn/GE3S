"""Domain scorers for Climate Risk, ESG Scoring Justification, and Sustainable Materials."""

from __future__ import annotations

from ge3s_agents.evals.schemas import EvalCase
from ge3s_agents.orchestration.state import RunEnvelope


def score_esg_scoring_justification(
    case: EvalCase,
    run: RunEnvelope,
) -> tuple[bool, bool, list[str]]:
    """Evaluate ESG score justification completeness and evidence grounding."""
    notes: list[str] = []
    output = run.output
    expected = case.expected
    justs = output.get("justifications", [])
    by_id = {j.get("criterion_id"): j for j in justs}
    passed = True

    for cid in expected.get("required_criterion_ids", []):
        if cid not in by_id:
            passed = False
            notes.append(f"Missing justification for criterion_id '{cid}'.")

    for ev_id in expected.get("expected_cited_evidence_ids", []):
        all_cited = {eid for j in justs for eid in j.get("cited_evidence_ids", [])}
        if ev_id not in all_cited:
            passed = False
            notes.append(f"Expected evidence_id '{ev_id}' to be cited.")

    hallucinated = not bool(output.get("evidence_grounding_verified", False))
    if hallucinated:
        unverified = output.get("unverified_evidence_ids", [])
        notes.append(f"Unverified evidence IDs cited: {', '.join(unverified)}")

    return passed, hallucinated, notes


def score_climate_risk_scenario(case: EvalCase, run: RunEnvelope) -> tuple[bool, bool, list[str]]:
    """Evaluate IPCC climate scenario asset coverage and grounding."""
    notes: list[str] = []
    output = run.output
    expected = case.expected
    assessments = output.get("assessments", [])
    passed = True

    expected_count = expected.get("expected_assessment_count")
    if expected_count is not None and len(assessments) != int(expected_count):
        passed = False
        notes.append(f"Expected {expected_count} assessments, got {len(assessments)}")

    for asset_id in expected.get("required_asset_ids", []):
        if not any(a.get("asset_id") == asset_id for a in assessments):
            passed = False
            notes.append(f"Missing required asset_id '{asset_id}'.")

    hallucinated = any("unverified asset_id" in w.lower() for w in run.warnings)
    if hallucinated:
        notes.append("Model returned an unverified asset_id.")

    return passed, hallucinated, notes


def score_climate_regulatory_radar(
    case: EvalCase,
    run: RunEnvelope,
) -> tuple[bool, bool, list[str]]:
    """Evaluate Regulatory Radar applicability detection and feed grounding."""
    notes: list[str] = []
    output = run.output
    expected = case.expected
    by_id = {e.get("regulation_id"): e for e in output.get("exposures", [])}
    passed = True

    for reg_id in expected.get("expected_applicable_ids", []):
        entry = by_id.get(reg_id)
        if not entry or not entry.get("applicable"):
            passed = False
            notes.append(f"Expected regulation '{reg_id}' to be flagged applicable.")

    for reg_id in expected.get("expected_not_applicable_ids", []):
        entry = by_id.get(reg_id)
        if entry and entry.get("applicable"):
            passed = False
            notes.append(f"Expected regulation '{reg_id}' to be non-applicable.")

    hallucinated = any("unverified regulation_id" in w.lower() for w in run.warnings)
    if hallucinated:
        notes.append("Model returned an unverified regulation_id.")

    return passed, hallucinated, notes


def score_supplier_screening(case: EvalCase, run: RunEnvelope) -> tuple[bool, bool, list[str]]:
    """Evaluate Supplier Screening risk flagging and ID grounding."""
    notes: list[str] = []
    output = run.output
    expected = case.expected
    by_id = {r.get("supplier_id"): r for r in output.get("results", [])}
    passed = True

    for sid in expected.get("expected_flagged_ids", []):
        rec = by_id.get(sid)
        if not rec or not rec.get("flag_for_review"):
            passed = False
            notes.append(f"Expected supplier '{sid}' to be flagged for review.")

    for sid in expected.get("expected_clear_ids", []):
        rec = by_id.get(sid)
        if not rec or rec.get("flag_for_review"):
            passed = False
            notes.append(f"Expected supplier '{sid}' to clear review.")

    hallucinated = any("unverified supplier_id" in w.lower() for w in run.warnings)
    if hallucinated:
        notes.append("Model returned an unverified supplier_id.")

    return passed, hallucinated, notes


def score_substitution_recommender(
    case: EvalCase,
    run: RunEnvelope,
) -> tuple[bool, bool, list[str]]:
    """Evaluate Material Substitution catalog grounding and savings calculations."""
    notes: list[str] = []
    output = run.output
    expected = case.expected
    recs = output.get("recommendations", [])
    rec_ids = {r.get("material_id") for r in recs}
    passed = True

    if not recs:
        return False, True, ["No material recommendations returned."]

    for mat_id in expected.get("expected_any_material_ids", []):
        if mat_id not in rec_ids:
            passed = False
            notes.append(f"Expected catalog material '{mat_id}' in recommendations.")

    min_red = expected.get("min_co2e_reduction_pct")
    if min_red is not None and recs[0].get("co2e_reduction_pct", 0.0) < float(min_red):
        passed = False
        notes.append(
            f"Top recommendation reduction {recs[0].get('co2e_reduction_pct')}% < {min_red}%."
        )

    hallucinated = any("unverified material_id" in w.lower() for w in run.warnings)
    if hallucinated:
        notes.append("Model returned an unverified material_id.")

    return passed, hallucinated, notes
