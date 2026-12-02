"""Month 5-8 Sustainable Materials & Supply Chain agents and registration helper."""

from __future__ import annotations

from ge3s_agents.agents.materials.catalog import (
    JsonMaterialCatalogRepository,
    MaterialCatalogRepository,
)
from ge3s_agents.agents.materials.substitution_recommender import SubstitutionRecommenderAgent
from ge3s_agents.agents.materials.supplier_screening import SupplierScreeningAgent
from ge3s_agents.orchestration.registry import AgentRegistry


def register_materials_agents(
    registry: AgentRegistry,
    *,
    materials_catalog_path: str | None = None,
    repository: MaterialCatalogRepository | None = None,
) -> None:
    """Register all Sustainable Materials agents on the shared registry."""
    repo = repository or JsonMaterialCatalogRepository(materials_catalog_path)
    registry.register(SupplierScreeningAgent())
    registry.register(SubstitutionRecommenderAgent(repository=repo))


__all__ = [
    "JsonMaterialCatalogRepository",
    "MaterialCatalogRepository",
    "SubstitutionRecommenderAgent",
    "SupplierScreeningAgent",
    "register_materials_agents",
]
