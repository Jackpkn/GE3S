"""Month 3-5 Climate Risk Assessment agents and registration helper."""

from __future__ import annotations

from ge3s_agents.agents.climate.regulatory_radar import RegulatoryRadarAgent
from ge3s_agents.agents.climate.repositories import (
    ClimateScenarioRepository,
    JsonClimateScenarioRepository,
    JsonRegulatoryFeedRepository,
    RegulatoryFeedRepository,
)
from ge3s_agents.agents.climate.risk_scenario import RiskScenarioAgent
from ge3s_agents.orchestration.registry import AgentRegistry


def register_climate_agents(
    registry: AgentRegistry,
    *,
    scenarios_path: str | None = None,
    regulatory_feed_path: str | None = None,
    scenario_repository: ClimateScenarioRepository | None = None,
    feed_repository: RegulatoryFeedRepository | None = None,
) -> None:
    """Register all Climate Risk Assessment agents on the shared registry."""
    sc_repo = scenario_repository or JsonClimateScenarioRepository(scenarios_path)
    fd_repo = feed_repository or JsonRegulatoryFeedRepository(regulatory_feed_path)
    registry.register(RiskScenarioAgent(repository=sc_repo))
    registry.register(RegulatoryRadarAgent(repository=fd_repo))


__all__ = [
    "ClimateScenarioRepository",
    "JsonClimateScenarioRepository",
    "JsonRegulatoryFeedRepository",
    "RegulatoryFeedRepository",
    "RegulatoryRadarAgent",
    "RiskScenarioAgent",
    "register_climate_agents",
]
