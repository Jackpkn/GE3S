"""Month 2-3 SDM (Sustainable Data Management) agents and registration helper."""

from __future__ import annotations

from ge3s_agents.agents.sdm.normalisation import DataNormalisationAgent
from ge3s_agents.agents.sdm.validation import DataValidationAgent
from ge3s_agents.orchestration.registry import AgentRegistry


def register_sdm_agents(registry: AgentRegistry) -> None:
    """Register all SDM agents on the shared orchestrator registry."""
    registry.register(DataValidationAgent())
    registry.register(DataNormalisationAgent())


__all__ = [
    "DataNormalisationAgent",
    "DataValidationAgent",
    "register_sdm_agents",
]
