"""Evaluation harness runner computing accuracy, hallucination rate, and latency."""

from __future__ import annotations

import asyncio
import json
import math
from pathlib import Path

from ge3s_agents.api.container import build_container
from ge3s_agents.evals.schemas import CaseOutcome, EvalCase, EvalSummary
from ge3s_agents.evals.scorers import score_case
from ge3s_agents.orchestration.graph import AgentOrchestrator

DEFAULT_GHG_DATASET = Path(__file__).parent / "datasets" / "ghg_cases.json"


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = max(0, math.ceil((pct / 100.0) * len(ordered)) - 1)
    return round(ordered[index], 2)


class EvaluationHarness:
    """Runs anonymised benchmark suites through the live or mocked orchestrator."""

    def __init__(self, orchestrator: AgentOrchestrator) -> None:
        self._orchestrator = orchestrator

    async def run_cases(
        self,
        cases: list[EvalCase],
        *,
        dataset_name: str = "custom",
    ) -> EvalSummary:
        """Execute all evaluation cases and aggregate quality/latency metrics."""
        outcomes: list[CaseOutcome] = []
        for case in cases:
            run = await self._orchestrator.invoke(
                agent_name=case.agent_name,
                payload=case.payload,
                caller_id=f"eval:{dataset_name}",
            )
            outcomes.append(score_case(case, run))

        total = len(outcomes)
        passed = sum(1 for o in outcomes if o.passed_accuracy)
        hallucinated = sum(1 for o in outcomes if o.hallucination_detected)
        latencies = [o.latency_ms for o in outcomes]

        return EvalSummary(
            dataset_name=dataset_name,
            total_cases=total,
            passed_cases=passed,
            accuracy_rate=round(passed / total, 4) if total else 0.0,
            hallucination_rate=round(hallucinated / total, 4) if total else 0.0,
            avg_latency_ms=round(sum(latencies) / total, 2) if total else 0.0,
            p95_latency_ms=_percentile(latencies, 95.0),
            total_tokens=sum(o.total_tokens for o in outcomes),
            total_ai_credits=round(sum(o.ai_credits for o in outcomes), 4),
            outcomes=outcomes,
        )

    async def run_dataset(self, dataset_path: Path = DEFAULT_GHG_DATASET) -> EvalSummary:
        """Load JSON test cases from disk and run the evaluation suite."""
        raw_cases = json.loads(dataset_path.read_text(encoding="utf-8"))
        cases = [EvalCase.model_validate(item) for item in raw_cases]
        return await self.run_cases(cases, dataset_name=dataset_path.stem)


async def _run_cli() -> None:
    container = build_container()
    harness = EvaluationHarness(container.orchestrator)
    summary = await harness.run_dataset(DEFAULT_GHG_DATASET)
    print(summary.model_dump_json(indent=2))


if __name__ == "__main__":
    asyncio.run(_run_cli())
