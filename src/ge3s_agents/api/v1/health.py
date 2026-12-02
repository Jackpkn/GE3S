"""Service health and provider readiness endpoint."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from ge3s_agents import __version__
from ge3s_agents.api.container import AppContainer
from ge3s_agents.api.deps import get_container

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: str
    version: str
    environment: str
    llm_provider: str
    standard_model: str
    fast_model: str
    registered_agents: int


@router.get("/health", response_model=HealthResponse)
async def health_check(
    container: Annotated[AppContainer, Depends(get_container)],
) -> HealthResponse:
    """Return service status and active non-secret provider metadata."""
    return HealthResponse(
        status="ok",
        version=__version__,
        environment=container.settings.ge3s_environment,
        llm_provider=container.llm.provider_name,
        standard_model=container.llm.resolve_model("standard"),
        fast_model=container.llm.resolve_model("fast"),
        registered_agents=len(container.registry.list_specs()),
    )
