"""GE3S AI conversational endpoint dispatching to task-specific agents."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from ge3s_agents.api.container import AppContainer
from ge3s_agents.api.deps import get_container, require_api_key
from ge3s_agents.conversational.assistant import GE3SAIConversationalLayer
from ge3s_agents.conversational.schemas import ChatRequest, ChatResponse

router = APIRouter(prefix="/chat", tags=["conversational"])


@router.post("", response_model=ChatResponse)
async def chat_with_ge3s_ai(
    body: ChatRequest,
    caller_id: Annotated[str, Depends(require_api_key)],
    container: Annotated[AppContainer, Depends(get_container)],
) -> ChatResponse:
    """Talk directly to GE3S AI; routes to task-specific agents when appropriate."""
    assistant = GE3SAIConversationalLayer(
        registry=container.registry,
        orchestrator=container.orchestrator,
        llm=container.llm,
        pricing_config_path=container.settings.ge3s_pricing_config_path,
    )
    return await assistant.respond(body, caller_id=caller_id)
