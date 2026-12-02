"""Multi-agent pipeline endpoints chaining interconnected GE3S sustainability tools."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from ge3s_agents.api.deps import get_orchestrator, require_api_key
from ge3s_agents.orchestration.graph import AgentOrchestrator
from ge3s_agents.orchestration.pipeline import (
    SDMToGHGPipeline,
    SDMToGHGPipelineRequest,
    SDMToGHGPipelineResponse,
)

router = APIRouter(prefix="/pipelines", tags=["pipelines"])


@router.post("/sdm-to-ghg", response_model=SDMToGHGPipelineResponse)
async def run_sdm_to_ghg_pipeline(
    body: SDMToGHGPipelineRequest,
    caller_id: Annotated[str, Depends(require_api_key)],
    orchestrator: Annotated[AgentOrchestrator, Depends(get_orchestrator)],
) -> SDMToGHGPipelineResponse:
    """Run raw client records through SDM Normalise -> Validate -> GHG EF -> Narrative."""
    pipeline = SDMToGHGPipeline(orchestrator)
    return await pipeline.run(body, caller_id=f"{body.source_layer}:{caller_id}")
