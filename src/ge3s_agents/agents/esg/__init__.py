"""Month 3-4 ESG Rating & Scoring agents and registration helper."""

from __future__ import annotations

from ge3s_agents.agents.esg.catalog import (
    ESGFrameworkRepository,
    JsonESGFrameworkRepository,
)
from ge3s_agents.agents.esg.gap_analysis import GapAnalysisAgent
from ge3s_agents.agents.esg.scoring_justification import ScoringJustificationAgent
from ge3s_agents.orchestration.registry import AgentRegistry


def register_esg_agents(
    registry: AgentRegistry,
    *,
    esg_framework_path: str | None = None,
    repository: ESGFrameworkRepository | None = None,
) -> None:
    """Register all ESG Rating & Scoring agents on the shared orchestrator registry."""
    repo = repository or JsonESGFrameworkRepository(esg_framework_path)
    registry.register(GapAnalysisAgent(repository=repo))
    registry.register(ScoringJustificationAgent())


__all__ = [
    "ESGFrameworkRepository",
    "GapAnalysisAgent",
    "JsonESGFrameworkRepository",
    "ScoringJustificationAgent",
    "register_esg_agents",
]
