"""Long-term organization memory inspection, search, upsert, and deletion endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from ge3s_agents.api.container import AppContainer
from ge3s_agents.api.deps import get_container, require_api_key
from ge3s_agents.core.security import scrub_pii
from ge3s_agents.memory.schemas import MemoryCategory, MemoryRecord, MemoryUpsertInput

router = APIRouter(prefix="/memory", tags=["memory"])


class _MemoryListResponse(BaseModel):
    memories: list[MemoryRecord]


@router.get("", response_model=_MemoryListResponse)
async def list_or_search_memories(
    caller_id: Annotated[str, Depends(require_api_key)],
    container: Annotated[AppContainer, Depends(get_container)],
    category: MemoryCategory | None = None,
    query: Annotated[str | None, Query(max_length=200)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> _MemoryListResponse:
    if query and query.strip():
        memories = await container.memory_store.retrieve_relevant_memories(
            namespace=caller_id, query=query, limit=limit
        )
        if category is not None:
            memories = [m for m in memories if m.category == category]
    else:
        memories = await container.memory_store.list_memories(
            namespace=caller_id, category=category, limit=limit
        )
    return _MemoryListResponse(memories=memories)


@router.post("", response_model=MemoryRecord, status_code=201)
async def upsert_memory(
    body: MemoryUpsertInput,
    caller_id: Annotated[str, Depends(require_api_key)],
    container: Annotated[AppContainer, Depends(get_container)],
) -> MemoryRecord:
    clean_content, _ = scrub_pii(body.content)
    cleaned = body.model_copy(update={"content": clean_content})
    return await container.memory_store.upsert_memory(namespace=caller_id, item=cleaned)


@router.delete("/{memory_id}")
async def delete_memory(
    memory_id: str,
    caller_id: Annotated[str, Depends(require_api_key)],
    container: Annotated[AppContainer, Depends(get_container)],
) -> dict[str, bool]:
    deleted = await container.memory_store.delete_memory(
        namespace=caller_id, memory_id=memory_id
    )
    if not deleted:
        raise HTTPException(status_code=404, detail="Memory item not found.")
    return {"deleted": True}
