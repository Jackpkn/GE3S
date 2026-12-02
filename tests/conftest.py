"""Shared pytest fixtures for unit and API tests."""

from __future__ import annotations

from collections.abc import AsyncIterator

import httpx
import pytest

from ge3s_agents.core.config import Settings
from ge3s_agents.main import create_app
from ge3s_agents.orchestration.store import SQLiteRunLogStore
from tests.fakes import FakeLLMProvider, default_mock_responder


@pytest.fixture
def test_settings() -> Settings:
    return Settings(
        ge3s_environment="development",
        ge3s_api_keys="test-secret-key",
        ge3s_llm_provider="bedrock",
        ge3s_audit_db_path=":memory:",
        ge3s_max_retries=3,
    )


@pytest.fixture
def test_store() -> SQLiteRunLogStore:
    return SQLiteRunLogStore(":memory:")


@pytest.fixture
async def api_client(
    test_settings: Settings,
    test_store: SQLiteRunLogStore,
) -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(
        settings=test_settings,
        llm=FakeLLMProvider(responder=default_mock_responder),
        store=test_store,
    )
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client
