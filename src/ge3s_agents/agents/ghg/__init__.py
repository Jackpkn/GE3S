"""Month 1-2 GHG Accounting agents and registration helper."""

from __future__ import annotations

from ge3s_agents.agents.ghg.ef_selector import EmissionFactorSelectorAgent
from ge3s_agents.agents.ghg.report_narrative import ReportNarrativeAgent
from ge3s_agents.orchestration.registry import AgentRegistry


def register_ghg_agents(registry: AgentRegistry) -> None:
    """Register all GHG Accounting agents on the shared orchestrator registry."""
    registry.register(EmissionFactorSelectorAgent())
    registry.register(ReportNarrativeAgent())


__all__ = [
    "EmissionFactorSelectorAgent",
    "ReportNarrativeAgent",
    "register_ghg_agents",
]
