"""Agent discovery, invocation, and audit history endpoints for GE3S AI."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from ge3s_agents.agents.base import AgentSpec
from ge3s_agents.api.deps import get_orchestrator, get_registry, get_store, require_api_key
from ge3s_agents.orchestration.graph import AgentOrchestrator
from ge3s_agents.orchestration.registry import AgentRegistry
from ge3s_agents.orchestration.state import RunEnvelope
from ge3s_agents.orchestration.store import RunAuditRecord, RunLogStore

router = APIRouter(prefix="/agents", tags=["agents"])


class AgentInvokeRequest(BaseModel):
    """Contract used by GE3S AI conversational layer to call task-specific agents."""

    payload: dict[str, Any]
    source_layer: str = Field(
        default="ge3s_ai_conversational",
        description="Identifies calling layer (kept decoupled from task agents).",
    )


class AgentListResponse(BaseModel):
    agents: list[AgentSpec]


class RunHistoryResponse(BaseModel):
    runs: list[RunAuditRecord]


@router.get("", response_model=AgentListResponse)
async def list_agents(
    _caller: Annotated[str, Depends(require_api_key)],
    registry: Annotated[AgentRegistry, Depends(get_registry)],
) -> AgentListResponse:
    """Expose discoverable agent schemas for GE3S AI tool routing."""
    return AgentListResponse(agents=registry.list_specs())


@router.get("/runs", response_model=RunHistoryResponse)
async def list_recent_runs(
    _caller: Annotated[str, Depends(require_api_key)],
    store: Annotated[RunLogStore, Depends(get_store)],
    limit: Annotated[int, Query(ge=1, le=200)] = 25,
) -> RunHistoryResponse:
    """List recent agent execution audit records (scrubbed, telemetry-only)."""
    return RunHistoryResponse(runs=await store.list_recent(limit=limit))


@router.post("/{agent_name}/invoke", response_model=RunEnvelope)
async def invoke_agent(
    agent_name: str,
    body: AgentInvokeRequest,
    caller_id: Annotated[str, Depends(require_api_key)],
    orchestrator: Annotated[AgentOrchestrator, Depends(get_orchestrator)],
) -> RunEnvelope:
    """Route a task request to a registered domain agent through LangGraph."""
    return await orchestrator.invoke(
        agent_name=agent_name,
        payload=body.payload,
        caller_id=f"{body.source_layer}:{caller_id}",
    )
