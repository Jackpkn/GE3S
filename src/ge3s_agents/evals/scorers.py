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


def build_default_scorer_registry() -> ScorerRegistry:
    """Create a ScorerRegistry pre-loaded with all active domain scorers."""
    registry = ScorerRegistry()
    registry.register("ghg.emission_factor_selector", score_ef_selector)
    registry.register("ghg.report_narrative", score_report_narrative)
    return registry
