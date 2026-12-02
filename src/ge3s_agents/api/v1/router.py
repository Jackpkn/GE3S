"""Aggregates all v1 API sub-routers."""

from __future__ import annotations

from fastapi import APIRouter

from ge3s_agents.api.v1.agents import router as agents_router
from ge3s_agents.api.v1.credits import router as credits_router
from ge3s_agents.api.v1.health import router as health_router

api_v1_router = APIRouter()
api_v1_router.include_router(health_router)
api_v1_router.include_router(agents_router)
api_v1_router.include_router(credits_router)
