"""Application dependency container wiring providers, registry, store, and orchestrator."""

from __future__ import annotations

from dataclasses import dataclass

from ge3s_agents.agents.climate import register_climate_agents
from ge3s_agents.agents.esg import register_esg_agents
from ge3s_agents.agents.ghg import register_ghg_agents
from ge3s_agents.agents.sdm import register_sdm_agents
from ge3s_agents.core.config import Settings, get_settings
from ge3s_agents.llm.base import LLMProvider
from ge3s_agents.llm.factory import create_llm_provider
from ge3s_agents.orchestration.graph import AgentOrchestrator
from ge3s_agents.orchestration.registry import AgentRegistry
from ge3s_agents.orchestration.store import RunLogStore, SQLiteRunLogStore


@dataclass(slots=True)
class AppContainer:
    """Shared runtime dependencies attached to FastAPI app state."""

    settings: Settings
    llm: LLMProvider
    registry: AgentRegistry
    store: RunLogStore
    orchestrator: AgentOrchestrator


def build_default_registry(
    *,
    ef_catalog_path: str | None = None,
    esg_framework_path: str | None = None,
    climate_scenarios_path: str | None = None,
    regulatory_feed_path: str | None = None,
) -> AgentRegistry:
    """Register all active GE3S domain agents across tools."""
    registry = AgentRegistry()
    register_ghg_agents(registry, ef_catalog_path=ef_catalog_path)
    register_sdm_agents(registry)
    register_esg_agents(registry, esg_framework_path=esg_framework_path)
    register_climate_agents(
        registry,
        scenarios_path=climate_scenarios_path,
        regulatory_feed_path=regulatory_feed_path,
    )
    return registry


def build_container(
    *,
    settings: Settings | None = None,
    llm: LLMProvider | None = None,
    store: RunLogStore | None = None,
    registry: AgentRegistry | None = None,
) -> AppContainer:
    """Assemble runtime dependencies with clean override hooks for testing."""
    cfg = settings or get_settings()
    active_llm = llm or create_llm_provider(cfg)
    active_store = store or SQLiteRunLogStore(cfg.ge3s_audit_db_path)
    active_registry = registry or build_default_registry(
        ef_catalog_path=cfg.ge3s_ef_catalog_path,
        esg_framework_path=cfg.ge3s_esg_framework_path,
        climate_scenarios_path=cfg.ge3s_climate_scenarios_path,
        regulatory_feed_path=cfg.ge3s_regulatory_feed_path,
    )
    orchestrator = AgentOrchestrator(
        registry=active_registry,
        llm=active_llm,
        store=active_store,
        max_retries=cfg.ge3s_max_retries,
        pricing_config_path=cfg.ge3s_pricing_config_path,
    )
    return AppContainer(
        settings=cfg,
        llm=active_llm,
        registry=active_registry,
        store=active_store,
        orchestrator=orchestrator,
    )
