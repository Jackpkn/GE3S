"""FastAPI application factory, exception handlers, and ASGI runner."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from ge3s_agents import __version__
from ge3s_agents.api.container import AppContainer, build_container
from ge3s_agents.api.middleware import RequestContextMiddleware
from ge3s_agents.api.v1.router import api_v1_router
from ge3s_agents.conversational.assistant import flush_background_memory_tasks
from ge3s_agents.core.config import Settings, get_settings
from ge3s_agents.core.exceptions import GE3SAgentError
from ge3s_agents.core.logging import configure_logging, get_logger
from ge3s_agents.llm.base import LLMProvider
from ge3s_agents.memory.store import MemoryStore
from ge3s_agents.orchestration.store import RunLogStore

logger = get_logger(__name__)


def create_app(
    *,
    settings: Settings | None = None,
    llm: LLMProvider | None = None,
    store: RunLogStore | None = None,
    memory_store: MemoryStore | None = None,
) -> FastAPI:
    """Build a configured FastAPI application instance."""
    cfg = settings or get_settings()
    configure_logging(cfg.ge3s_log_level, json_logs=cfg.use_json_logs)
    container: AppContainer = build_container(
        settings=cfg, llm=llm, store=store, memory_store=memory_store
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        logger.info(
            "service_started",
            version=__version__,
            environment=cfg.ge3s_environment,
            provider=container.llm.provider_name,
            agents=len(container.registry.list_specs()),
        )
        yield
        await flush_background_memory_tasks()
        logger.info("service_stopped")

    docs_enabled = cfg.ge3s_environment != "production"
    application = FastAPI(
        title=cfg.project_name,
        version=__version__,
        docs_url="/docs" if docs_enabled else None,
        openapi_url=f"{cfg.api_v1_prefix}/openapi.json" if docs_enabled else None,
        redoc_url=None,
        lifespan=lifespan,
    )
    application.state.container = container
    application.add_middleware(RequestContextMiddleware)
    application.include_router(api_v1_router, prefix=cfg.api_v1_prefix)

    @application.get("/", include_in_schema=False)
    async def root() -> dict[str, object]:
        return {
            "service": cfg.project_name,
            "version": __version__,
            "docs": "/docs" if docs_enabled else None,
            "health": f"{cfg.api_v1_prefix}/health",
            "agents": f"{cfg.api_v1_prefix}/agents",
        }

    @application.exception_handler(GE3SAgentError)
    async def handle_domain_error(_request: Request, exc: GE3SAgentError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": exc.error_code,
                    "message": exc.message,
                    "details": exc.details,
                }
            },
        )

    return application


def run() -> None:
    """Start the Uvicorn ASGI server via CLI entrypoint."""
    cfg = get_settings()
    uvicorn.run(
        "ge3s_agents.main:create_app",
        factory=True,
        host=cfg.ge3s_host,
        port=cfg.ge3s_port,
        reload=cfg.ge3s_environment == "development",
    )
