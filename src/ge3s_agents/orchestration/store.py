"""Audit log persistence repository (SQLite default, Postgres-swappable contract)."""

from __future__ import annotations

import asyncio
import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, Protocol

from pydantic import BaseModel, Field


class RunAuditRecord(BaseModel):
    """Immutable audit log entry recorded for every agent run."""

    run_id: str
    created_at: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())
    agent_name: str
    tool_suite: str
    caller_id: str
    status: Literal["succeeded", "failed"]
    provider: str = "deterministic"
    model_id: str = "deterministic"
    llm_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    ai_credits: float = 0.0
    latency_ms: float = 0.0
    pii_redactions: int = 0
    error_code: str | None = None


class AgentObservedStats(BaseModel):
    """Observed live run averages per agent from audit telemetry."""

    agent_name: str
    run_count: int
    avg_input_tokens: float
    avg_output_tokens: float
    avg_cost_usd: float
    avg_ai_credits: float
    avg_latency_ms: float


class RunLogStore(Protocol):
    """Storage protocol for agent run auditing and credit telemetry."""

    async def save(self, record: RunAuditRecord) -> None: ...

    async def list_recent(self, limit: int = 50) -> list[RunAuditRecord]: ...

    async def summarize_by_agent(self) -> list[AgentObservedStats]: ...


class SQLiteRunLogStore:
    """Zero-infra local SQLite implementation of RunLogStore."""

    def __init__(self, db_path: str) -> None:
        self._db_path = db_path
        self._lock = threading.Lock()
        self._memory_conn: sqlite3.Connection | None = None
        if db_path == ":memory:":
            self._memory_conn = sqlite3.connect(":memory:", check_same_thread=False)
            self._memory_conn.row_factory = sqlite3.Row
        else:
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        if self._memory_conn is not None:
            return self._memory_conn
        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS agent_runs (
                    run_id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    agent_name TEXT NOT NULL,
                    tool_suite TEXT NOT NULL,
                    caller_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    model_id TEXT NOT NULL,
                    llm_calls INTEGER NOT NULL,
                    input_tokens INTEGER NOT NULL,
                    output_tokens INTEGER NOT NULL,
                    cost_usd REAL NOT NULL,
                    ai_credits REAL NOT NULL,
                    latency_ms REAL NOT NULL,
                    pii_redactions INTEGER NOT NULL,
                    error_code TEXT
                )
                """
            )

    def _save_sync(self, record: RunAuditRecord) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO agent_runs (
                    run_id, created_at, agent_name, tool_suite, caller_id, status,
                    provider, model_id, llm_calls, input_tokens, output_tokens,
                    cost_usd, ai_credits, latency_ms, pii_redactions, error_code
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.run_id,
                    record.created_at,
                    record.agent_name,
                    record.tool_suite,
                    record.caller_id,
                    record.status,
                    record.provider,
                    record.model_id,
                    record.llm_calls,
                    record.input_tokens,
                    record.output_tokens,
                    record.cost_usd,
                    record.ai_credits,
                    record.latency_ms,
                    record.pii_redactions,
                    record.error_code,
                ),
            )

    def _list_recent_sync(self, limit: int) -> list[RunAuditRecord]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM agent_runs ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [RunAuditRecord.model_validate(dict(row)) for row in rows]

    def _summarize_sync(self) -> list[AgentObservedStats]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT
                    agent_name,
                    COUNT(*) AS run_count,
                    ROUND(AVG(input_tokens), 2) AS avg_input_tokens,
                    ROUND(AVG(output_tokens), 2) AS avg_output_tokens,
                    ROUND(AVG(cost_usd), 6) AS avg_cost_usd,
                    ROUND(AVG(ai_credits), 4) AS avg_ai_credits,
                    ROUND(AVG(latency_ms), 2) AS avg_latency_ms
                FROM agent_runs
                WHERE status = 'succeeded'
                GROUP BY agent_name
                ORDER BY agent_name
                """
            ).fetchall()
        return [AgentObservedStats.model_validate(dict(row)) for row in rows]

    async def save(self, record: RunAuditRecord) -> None:
        await asyncio.to_thread(self._save_sync, record)

    async def list_recent(self, limit: int = 50) -> list[RunAuditRecord]:
        return await asyncio.to_thread(self._list_recent_sync, limit)

    async def summarize_by_agent(self) -> list[AgentObservedStats]:
        return await asyncio.to_thread(self._summarize_sync)
