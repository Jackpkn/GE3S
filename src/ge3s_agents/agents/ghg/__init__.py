"""Month 1-2 GHG Accounting agents and registration helper."""

from __future__ import annotations

from ge3s_agents.agents.ghg.ef_catalog import (
    EmissionFactorRepository,
    JsonEmissionFactorRepository,
)
from ge3s_agents.agents.ghg.ef_selector import EmissionFactorSelectorAgent
from ge3s_agents.agents.ghg.report_narrative import ReportNarrativeAgent
from ge3s_agents.orchestration.registry import AgentRegistry


def register_ghg_agents(
    registry: AgentRegistry,
    *,
    ef_catalog_path: str | None = None,
    ef_repository: EmissionFactorRepository | None = None,
) -> None:
    """Register all GHG Accounting agents on the shared orchestrator registry."""
    repo = ef_repository or JsonEmissionFactorRepository(ef_catalog_path)
    registry.register(EmissionFactorSelectorAgent(repository=repo))
    registry.register(ReportNarrativeAgent())


__all__ = [
    "EmissionFactorRepository",
    "EmissionFactorSelectorAgent",
    "JsonEmissionFactorRepository",
    "ReportNarrativeAgent",
    "register_ghg_agents",
]
