"""Central registry mapping canonical task names to domain agents."""

from __future__ import annotations

from typing import Any

from ge3s_agents.agents.base import AgentSpec, BaseAgent
from ge3s_agents.core.exceptions import AgentNotFoundError


class AgentRegistry:
    """Thread-safe in-memory registry shared across all five GE3S tools."""

    def __init__(self) -> None:
        self._agents: dict[str, BaseAgent[Any, Any]] = {}

    def register(self, agent: BaseAgent[Any, Any]) -> None:
        """Register a domain agent by its unique canonical name."""
        if agent.name in self._agents:
            raise ValueError(f"Agent '{agent.name}' is already registered.")
        self._agents[agent.name] = agent

    def get(self, agent_name: str) -> BaseAgent[Any, Any]:
        """Resolve an agent or raise AgentNotFoundError."""
        agent = self._agents.get(agent_name)
        if agent is None:
            available = sorted(self._agents.keys())
            raise AgentNotFoundError(
                f"Unknown agent '{agent_name}'.",
                details={"available_agents": available},
            )
        return agent

    def list_specs(self) -> list[AgentSpec]:
        """Return discoverable specs for every registered agent."""
        return [self._agents[name].spec() for name in sorted(self._agents.keys())]
