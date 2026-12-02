"""Persistent multi-thread conversation endpoints for the GE3S AI console."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from ge3s_agents.api.container import AppContainer
from ge3s_agents.api.deps import get_container, require_api_key
from ge3s_agents.memory.schemas import ChatThreadDetail, ChatThreadSummary

router = APIRouter(prefix="/threads", tags=["threads"])


class _CreateThreadRequest(BaseModel):
    title: str | None = Field(default=None, max_length=120)


class _RenameThreadRequest(BaseModel):
    title: str = Field(min_length=1, max_length=120)


class _ThreadListResponse(BaseModel):
    threads: list[ChatThreadSummary]


@router.get("", response_model=_ThreadListResponse)
async def list_threads(
    caller_id: Annotated[str, Depends(require_api_key)],
    container: Annotated[AppContainer, Depends(get_container)],
    search: Annotated[str | None, Query(max_length=120)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> _ThreadListResponse:
    threads = await container.memory_store.list_threads(
        namespace=caller_id, limit=limit, search=search
    )
    return _ThreadListResponse(threads=threads)


@router.post("", response_model=ChatThreadSummary, status_code=201)
async def create_thread(
    body: _CreateThreadRequest,
    caller_id: Annotated[str, Depends(require_api_key)],
    container: Annotated[AppContainer, Depends(get_container)],
) -> ChatThreadSummary:
    return await container.memory_store.create_thread(
        namespace=caller_id, title=body.title
    )


@router.get("/{thread_id}", response_model=ChatThreadDetail)
async def get_thread(
    thread_id: str,
    caller_id: Annotated[str, Depends(require_api_key)],
    container: Annotated[AppContainer, Depends(get_container)],
) -> ChatThreadDetail:
    detail = await container.memory_store.get_thread(
        namespace=caller_id, thread_id=thread_id
    )
    if detail is None:
        raise HTTPException(status_code=404, detail="Thread not found.")
    return detail


@router.patch("/{thread_id}", response_model=ChatThreadSummary)
async def rename_thread(
    thread_id: str,
    body: _RenameThreadRequest,
    caller_id: Annotated[str, Depends(require_api_key)],
    container: Annotated[AppContainer, Depends(get_container)],
) -> ChatThreadSummary:
    updated = await container.memory_store.rename_thread(
        namespace=caller_id, thread_id=thread_id, title=body.title
    )
    if updated is None:
        raise HTTPException(status_code=404, detail="Thread not found.")
    return updated


@router.delete("/{thread_id}")
async def delete_thread(
    thread_id: str,
    caller_id: Annotated[str, Depends(require_api_key)],
    container: Annotated[AppContainer, Depends(get_container)],
) -> dict[str, bool]:
    deleted = await container.memory_store.delete_thread(
        namespace=caller_id, thread_id=thread_id
    )
    if not deleted:
        raise HTTPException(status_code=404, detail="Thread not found.")
    return {"deleted": True}
