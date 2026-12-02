"""GE3S AI conversational endpoints (standard JSON and live SSE streaming)."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from ge3s_agents.api.container import AppContainer
from ge3s_agents.api.deps import get_container, require_api_key
from ge3s_agents.conversational.assistant import GE3SAIConversationalLayer
from ge3s_agents.conversational.schemas import ChatRequest, ChatResponse

router = APIRouter(prefix="/chat", tags=["conversational"])

_SSE_HEADERS = {
    "Cache-Control": "no-cache, no-transform",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
}


def _build_assistant(container: AppContainer) -> GE3SAIConversationalLayer:
    return GE3SAIConversationalLayer(
        registry=container.registry,
        orchestrator=container.orchestrator,
        llm=container.llm,
        pricing_config_path=container.settings.ge3s_pricing_config_path,
        memory_store=container.memory_store,
    )


@router.post("", response_model=ChatResponse)
async def chat_with_ge3s_ai(
    body: ChatRequest,
    caller_id: Annotated[str, Depends(require_api_key)],
    container: Annotated[AppContainer, Depends(get_container)],
) -> ChatResponse:
    """Talk directly to GE3S AI; routes to task-specific agents when appropriate."""
    return await _build_assistant(container).respond(body, caller_id=caller_id)


@router.post("/stream")
async def stream_chat_with_ge3s_ai(
    body: ChatRequest,
    caller_id: Annotated[str, Depends(require_api_key)],
    container: Annotated[AppContainer, Depends(get_container)],
) -> StreamingResponse:
    """Stream live status updates, thread/memory metadata, agent output, and tokens via SSE."""
    assistant = _build_assistant(container)

    async def _event_stream() -> AsyncIterator[str]:
        async for event in assistant.respond_stream(body, caller_id=caller_id):
            name = event["event"]
            payload = json.dumps(event["data"], ensure_ascii=False)
            yield f"event: {name}\ndata: {payload}\n\n"

    return StreamingResponse(
        _event_stream(),
        media_type="text/event-stream",
        headers=_SSE_HEADERS,
    )
