"""Reusable FastAPI dependency providers and API-key guard."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Header, Request

from ge3s_agents.api.container import AppContainer
from ge3s_agents.core.security import verify_api_key
from ge3s_agents.orchestration.graph import AgentOrchestrator
from ge3s_agents.orchestration.registry import AgentRegistry
from ge3s_agents.orchestration.store import RunLogStore


def get_container(request: Request) -> AppContainer:
    """Retrieve the wired AppContainer from FastAPI app state."""
    return request.app.state.container


def require_api_key(
    container: Annotated[AppContainer, Depends(get_container)],
    x_api_key: Annotated[str | None, Header(alias="X-API-Key")] = None,
) -> str:
    """Authenticate calls from GE3S AI or internal services via X-API-Key."""
    return verify_api_key(x_api_key, container.settings.parsed_api_keys)


def get_orchestrator(
    container: Annotated[AppContainer, Depends(get_container)],
) -> AgentOrchestrator:
    return container.orchestrator


def get_registry(
    container: Annotated[AppContainer, Depends(get_container)],
) -> AgentRegistry:
    return container.registry


def get_store(
    container: Annotated[AppContainer, Depends(get_container)],
) -> RunLogStore:
    return container.store
