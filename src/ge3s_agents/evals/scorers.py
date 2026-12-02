"""Extensible scorer registry for GE3S domain agent evaluation."""

from __future__ import annotations

from collections.abc import Callable

from ge3s_agents.evals.schemas import CaseOutcome, EvalCase
from ge3s_agents.orchestration.state import RunEnvelope

ScorerFn = Callable[[EvalCase, RunEnvelope], tuple[bool, bool, list[str]]]


class ScorerRegistry:
    """Maps canonical agent names to domain accuracy & hallucination scorers."""

    def __init__(self) -> None:
        self._scorers: dict[str, ScorerFn] = {}

    def register(self, agent_name: str, scorer: ScorerFn) -> None:
        self._scorers[agent_name] = scorer

    def score(self, case: EvalCase, run: RunEnvelope) -> CaseOutcome:
        scorer = self._scorers.get(case.agent_name)
        if scorer is None:
            passed, hallucinated, notes = True, False, ["No domain scorer registered."]
        else:
            passed, hallucinated, notes = scorer(case, run)

        return CaseOutcome(
            case_id=case.case_id,
            agent_name=case.agent_name,
            passed_accuracy=passed,
            hallucination_detected=hallucinated,
            latency_ms=run.telemetry.latency_ms,
            total_tokens=run.telemetry.usage.total_tokens,
            ai_credits=run.telemetry.ai_credits,
            notes=notes,
        )


def score_ef_selector(case: EvalCase, run: RunEnvelope) -> tuple[bool, bool, list[str]]:
    """Evaluate Emission Factor Selector accuracy and catalog grounding."""
    notes: list[str] = []
    output = run.output
    expected = case.expected
    matched = output.get("matched_factor", {})

    passed = True
    if "ef_id" in expected and matched.get("ef_id") != expected["ef_id"]:
        passed = False
        notes.append(f"Expected ef_id={expected['ef_id']}, got {matched.get('ef_id')}")

    if "source" in expected and matched.get("source") != expected["source"]:
        passed = False
        notes.append(f"Expected source={expected['source']}, got {matched.get('source')}")

    if "tco2e" in expected:
        actual_tco2e = output.get("calculated_tco2e")
        if actual_tco2e is None or abs(actual_tco2e - float(expected["tco2e"])) > 0.05:
            passed = False
            notes.append(f"Expected tco2e~{expected['tco2e']}, got {actual_tco2e}")

    hallucinated = any("unverified ef_id" in w.lower() for w in run.warnings)
    if hallucinated:
        notes.append("Model attempted an unverified emission factor ID.")

    return passed, hallucinated, notes


def score_report_narrative(case: EvalCase, run: RunEnvelope) -> tuple[bool, bool, list[str]]:
    """Evaluate Report Narrative section completeness and numeric grounding."""
    notes: list[str] = []
    output = run.output
    expected = case.expected

    sections = output.get("sections", [])
    returned_ids = {sec.get("section_id") for sec in sections}
    required_ids = set(expected.get("required_sections", []))

    passed = True
    missing = sorted(required_ids - returned_ids)
    if missing:
        passed = False
        notes.append(f"Missing required sections: {', '.join(missing)}")

    empty_sections = [
        s.get("section_id", "?") for s in sections if len(s.get("commentary", "")) < 20
    ]
    if empty_sections:
        passed = False
        notes.append(f"Under-developed commentary in sections: {', '.join(empty_sections)}")

    hallucinated = not bool(output.get("grounding_verified", False))
    if hallucinated:
        ungrounded = output.get("ungrounded_numbers", [])
        notes.append(f"Ungrounded numeric values detected: {', '.join(ungrounded)}")

    return passed, hallucinated, notes


def score_sdm_validation(case: EvalCase, run: RunEnvelope) -> tuple[bool, bool, list[str]]:
    """Evaluate SDM Data Validation issue detection accuracy and grounding."""
    notes: list[str] = []
    output = run.output
    expected = case.expected
    passed = True

    if (
        "ready_for_reporting" in expected
        and output.get("ready_for_reporting") != expected["ready_for_reporting"]
    ):
        passed = False
        notes.append(
            f"Expected ready_for_reporting={expected['ready_for_reporting']}, "
            f"got {output.get('ready_for_reporting')}"
        )

    found_types = {issue.get("issue_type") for issue in output.get("issues", [])}
    required_types = set(expected.get("expected_issue_types", []))
    missing_types = sorted(required_types - found_types)
    if missing_types:
        passed = False
        notes.append(f"Missed expected issue types: {', '.join(missing_types)}")

    hallucinated = any("omitted remediation" in w.lower() for w in run.warnings)
    if hallucinated:
        notes.append("LLM omitted remediation for one or more deterministic findings.")

    return passed, hallucinated, notes


def score_sdm_normalisation(case: EvalCase, run: RunEnvelope) -> tuple[bool, bool, list[str]]:
    """Evaluate SDM Data Normalisation unit conversions and canonical schema coverage."""
    notes: list[str] = []
    output = run.output
    expected = case.expected
    records = output.get("records", [])
    passed = True

    if not records:
        return False, True, ["No normalised records returned."]

    first_norm = records[0].get("normalized", {})
    if "expected_unit" in expected and first_norm.get("unit") != expected["expected_unit"]:
        passed = False
        notes.append(
            f"Expected normalised unit={expected['expected_unit']}, got {first_norm.get('unit')}"
        )

    if "expected_first_value" in expected:
        actual = first_norm.get("value")
        target = float(expected["expected_first_value"])
        if actual is None or abs(float(actual) - target) > max(0.5, target * 0.01):
            passed = False
            notes.append(f"Expected first value~{target}, got {actual}")

    required_fields = set(expected.get("required_normalized_fields", []))
    missing_fields = sorted(required_fields - set(first_norm.keys()))
    if missing_fields:
        passed = False
        notes.append(f"Missing normalised fields: {', '.join(missing_fields)}")

    hallucinated = len(run.warnings) > 0
    if hallucinated:
        notes.extend(run.warnings)

    return passed, hallucinated, notes


def score_esg_gap_analysis(case: EvalCase, run: RunEnvelope) -> tuple[bool, bool, list[str]]:
    """Evaluate ESG Gap Analysis framework coverage, gap accuracy, and catalog grounding."""
    notes: list[str] = []
    output = run.output
    expected = case.expected
    gaps = output.get("gaps", [])
    status_by_id = {g.get("requirement_id"): g.get("status") for g in gaps}
    passed = True

    for fw in expected.get("required_frameworks", []):
        if fw not in output.get("frameworks_evaluated", []):
            passed = False
            notes.append(f"Missing framework '{fw}' in evaluation output.")

    for req_id in expected.get("expected_missing_ids", []):
        if status_by_id.get(req_id) != "missing":
            passed = False
            notes.append(
                f"Expected requirement '{req_id}' to be 'missing', got '{status_by_id.get(req_id)}'"
            )

    for req_id in expected.get("expected_compliant_ids", []):
        if status_by_id.get(req_id) not in ("compliant", "partial"):
            passed = False
            notes.append(
                f"Expected requirement '{req_id}' to be covered, got '{status_by_id.get(req_id)}'"
            )

    hallucinated = any("unverified requirement_id" in w.lower() for w in run.warnings)
    if hallucinated:
        notes.append("Model returned an unverified ESG requirement ID.")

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


def build_default_scorer_registry() -> ScorerRegistry:
    """Create a ScorerRegistry pre-loaded with all active domain scorers."""
    registry = ScorerRegistry()
    registry.register("ghg.emission_factor_selector", score_ef_selector)
    registry.register("ghg.report_narrative", score_report_narrative)
    registry.register("sdm.data_validation", score_sdm_validation)
    registry.register("sdm.data_normalisation", score_sdm_normalisation)
    registry.register("esg.gap_analysis", score_esg_gap_analysis)
    registry.register("climate.risk_scenario", score_climate_risk_scenario)
    registry.register("climate.regulatory_radar", score_climate_regulatory_radar)
    return registry
