"""Extensible scorer registry and GHG/SDM/ESG core domain evaluators."""

from __future__ import annotations

from collections.abc import Callable

from ge3s_agents.evals.schemas import CaseOutcome, EvalCase
from ge3s_agents.evals.scorers_extended import (
    score_climate_regulatory_radar,
    score_climate_risk_scenario,
    score_esg_scoring_justification,
    score_substitution_recommender,
    score_supplier_screening,
)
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
        actual = output.get("calculated_tco2e")
        if actual is None or abs(actual - float(expected["tco2e"])) > 0.05:
            passed = False
            notes.append(f"Expected tco2e~{expected['tco2e']}, got {actual}")

    hallucinated = any("unverified ef_id" in w.lower() for w in run.warnings)
    if hallucinated:
        notes.append("Model attempted an unverified emission factor ID.")
    return passed, hallucinated, notes


def score_report_narrative(case: EvalCase, run: RunEnvelope) -> tuple[bool, bool, list[str]]:
    """Evaluate Report Narrative section completeness and numeric grounding."""
    notes: list[str] = []
    output = run.output
    sections = output.get("sections", [])
    returned_ids = {sec.get("section_id") for sec in sections}
    missing = sorted(set(case.expected.get("required_sections", [])) - returned_ids)
    passed = True

    if missing:
        passed = False
        notes.append(f"Missing required sections: {', '.join(missing)}")

    empty = [s.get("section_id", "?") for s in sections if len(s.get("commentary", "")) < 20]
    if empty:
        passed = False
        notes.append(f"Under-developed commentary in sections: {', '.join(empty)}")

    hallucinated = not bool(output.get("grounding_verified", False))
    if hallucinated:
        bad = ", ".join(output.get("ungrounded_numbers", []))
        notes.append(f"Ungrounded numeric values: {bad}")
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
    missing_types = sorted(set(expected.get("expected_issue_types", [])) - found_types)
    if missing_types:
        passed = False
        notes.append(f"Missed expected issue types: {', '.join(missing_types)}")

    hallucinated = any("omitted remediation" in w.lower() for w in run.warnings)
    return passed, hallucinated, notes


def score_sdm_normalisation(case: EvalCase, run: RunEnvelope) -> tuple[bool, bool, list[str]]:
    """Evaluate SDM Data Normalisation unit conversions and canonical schema coverage."""
    notes: list[str] = []
    records = run.output.get("records", [])
    expected = case.expected
    if not records:
        return False, True, ["No normalised records returned."]

    first_norm = records[0].get("normalized", {})
    passed = True
    if "expected_unit" in expected and first_norm.get("unit") != expected["expected_unit"]:
        passed = False
        notes.append(f"Expected unit={expected['expected_unit']}, got {first_norm.get('unit')}")
    if "expected_first_value" in expected:
        actual = first_norm.get("value")
        target = float(expected["expected_first_value"])
        if actual is None or abs(float(actual) - target) > max(0.5, target * 0.01):
            passed = False
            notes.append(f"Expected first value~{target}, got {actual}")

    missing_fields = sorted(
        set(expected.get("required_normalized_fields", [])) - set(first_norm.keys())
    )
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
    status_by_id = {g.get("requirement_id"): g.get("status") for g in output.get("gaps", [])}
    passed = True

    for fw in expected.get("required_frameworks", []):
        if fw not in output.get("frameworks_evaluated", []):
            passed = False
            notes.append(f"Missing framework '{fw}'.")
    for req_id in expected.get("expected_missing_ids", []):
        if status_by_id.get(req_id) != "missing":
            passed = False
            notes.append(f"Expected '{req_id}' missing, got '{status_by_id.get(req_id)}'.")
    for req_id in expected.get("expected_compliant_ids", []):
        if status_by_id.get(req_id) not in ("compliant", "partial"):
            passed = False
            notes.append(f"Expected '{req_id}' covered, got '{status_by_id.get(req_id)}'.")

    hallucinated = any("unverified requirement_id" in w.lower() for w in run.warnings)
    return passed, hallucinated, notes


def build_default_scorer_registry() -> ScorerRegistry:
    """Create a ScorerRegistry pre-loaded with scorers for all 10 GE3S agents."""
    registry = ScorerRegistry()
    registry.register("ghg.emission_factor_selector", score_ef_selector)
    registry.register("ghg.report_narrative", score_report_narrative)
    registry.register("sdm.data_validation", score_sdm_validation)
    registry.register("sdm.data_normalisation", score_sdm_normalisation)
    registry.register("esg.gap_analysis", score_esg_gap_analysis)
    registry.register("esg.scoring_justification", score_esg_scoring_justification)
    registry.register("climate.risk_scenario", score_climate_risk_scenario)
    registry.register("climate.regulatory_radar", score_climate_regulatory_radar)
    registry.register("materials.supplier_screening", score_supplier_screening)
    registry.register("materials.substitution_recommender", score_substitution_recommender)
    return registry
