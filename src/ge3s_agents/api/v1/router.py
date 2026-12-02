"""Aggregates all v1 API sub-routers."""

from __future__ import annotations

from fastapi import APIRouter

from ge3s_agents.api.v1.agents import router as agents_router
from ge3s_agents.api.v1.chat import router as chat_router
from ge3s_agents.api.v1.credits import router as credits_router
from ge3s_agents.api.v1.health import router as health_router
from ge3s_agents.api.v1.memory import router as memory_router
from ge3s_agents.api.v1.pipelines import router as pipelines_router
from ge3s_agents.api.v1.threads import router as threads_router

api_v1_router = APIRouter()
api_v1_router.include_router(health_router)
api_v1_router.include_router(agents_router)
api_v1_router.include_router(chat_router)
api_v1_router.include_router(threads_router)
api_v1_router.include_router(memory_router)
api_v1_router.include_router(credits_router)
api_v1_router.include_router(pipelines_router)
