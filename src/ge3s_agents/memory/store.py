"""SQLite-backed short-term thread persistence and FTS5 long-term memory store."""

from __future__ import annotations

import asyncio
import json
import sqlite3
import threading
import uuid
from pathlib import Path
from typing import Any, Protocol

from ge3s_agents.memory.schemas import (
    ChatThreadDetail,
    ChatThreadSummary,
    MemoryCategory,
    MemoryRecord,
    MemoryUpsertInput,
    ThreadMessageRecord,
    ThreadSummaryRecord,
    utc_now_iso,
)

_DEFAULT_TITLE = "New conversation"


class MemoryStore(Protocol):
    """Storage protocol for multi-thread chat history and long-term org memory."""

    async def create_thread(
        self, *, namespace: str, title: str | None = None, thread_id: str | None = None
    ) -> ChatThreadSummary: ...

    async def list_threads(
        self, *, namespace: str, limit: int = 50, search: str | None = None
    ) -> list[ChatThreadSummary]: ...

    async def get_thread(self, *, namespace: str, thread_id: str) -> ChatThreadDetail | None: ...

    async def rename_thread(
        self, *, namespace: str, thread_id: str, title: str
    ) -> ChatThreadSummary | None: ...

    async def delete_thread(self, *, namespace: str, thread_id: str) -> bool: ...

    async def append_message(
        self, *, namespace: str, message: ThreadMessageRecord
    ) -> ChatThreadSummary: ...

    async def save_thread_summary(
        self, *, namespace: str, thread_id: str, summary: ThreadSummaryRecord
    ) -> bool: ...

    async def upsert_memory(
        self, *, namespace: str, item: MemoryUpsertInput
    ) -> MemoryRecord: ...

    async def list_memories(
        self,
        *,
        namespace: str,
        category: MemoryCategory | None = None,
        limit: int = 50,
    ) -> list[MemoryRecord]: ...

    async def retrieve_relevant_memories(
        self, *, namespace: str, query: str, limit: int = 10
    ) -> list[MemoryRecord]: ...

    async def delete_memory(self, *, namespace: str, memory_id: str) -> bool: ...


def _sanitize_fts_query(raw: str) -> str:
    """Turn free-form user text into a safe SQLite FTS5 OR-query without syntax errors."""
    tokens: list[str] = []
    current: list[str] = []
    for ch in raw.lower():
        if ch.isalnum() or ch == "_":
            current.append(ch)
        else:
            if len(current) >= 2:
                tokens.append("".join(current))
            current = []
    if len(current) >= 2:
        tokens.append("".join(current))
    unique = list(dict.fromkeys(tokens))[:14]
    return " OR ".join(f'"{tok}"' for tok in unique)


def _derive_thread_title(first_message: str) -> str:
    cleaned = " ".join(first_message.strip().split())
    if len(cleaned) <= 58:
        return cleaned or _DEFAULT_TITLE
    return cleaned[:55].rstrip() + "..."


class SQLiteMemoryStore:
    """Zero-infra SQLite store for chat threads and FTS5-indexed long-term memory."""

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
            conn = self._memory_conn
        else:
            conn = sqlite3.connect(self._db_path)
            conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS chat_threads (
                    thread_id TEXT PRIMARY KEY,
                    namespace TEXT NOT NULL,
                    title TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    tool_suites_json TEXT NOT NULL DEFAULT '[]',
                    invoked_agents_json TEXT NOT NULL DEFAULT '[]',
                    summary_json TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_chat_threads_ns_updated
                    ON chat_threads(namespace, updated_at DESC);

                CREATE TABLE IF NOT EXISTS chat_messages (
                    message_id TEXT PRIMARY KEY,
                    thread_id TEXT NOT NULL
                        REFERENCES chat_threads(thread_id) ON DELETE CASCADE,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    metadata_json TEXT NOT NULL DEFAULT '{}'
                );
                CREATE INDEX IF NOT EXISTS idx_chat_messages_thread_created
                    ON chat_messages(thread_id, created_at ASC);

                CREATE TABLE IF NOT EXISTS org_memories (
                    memory_id TEXT PRIMARY KEY,
                    namespace TEXT NOT NULL,
                    memory_key TEXT NOT NULL,
                    category TEXT NOT NULL,
                    content TEXT NOT NULL,
                    source_thread_id TEXT,
                    source_agent TEXT,
                    confidence REAL NOT NULL DEFAULT 0.9,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(namespace, memory_key)
                );
                CREATE INDEX IF NOT EXISTS idx_org_memories_ns_cat
                    ON org_memories(namespace, category, updated_at DESC);

                CREATE VIRTUAL TABLE IF NOT EXISTS org_memories_fts USING fts5(
                    memory_id UNINDEXED,
                    namespace UNINDEXED,
                    memory_key,
                    category,
                    content
                );
                """
            )
            cols = {r["name"] for r in conn.execute("PRAGMA table_info(chat_threads)").fetchall()}
            if "summary_json" not in cols:
                conn.execute("ALTER TABLE chat_threads ADD COLUMN summary_json TEXT")

    @staticmethod
    def _row_to_thread_summary(row: sqlite3.Row, message_count: int) -> ChatThreadSummary:
        raw_summary = dict(row).get("summary_json")
        return ChatThreadSummary(
            thread_id=row["thread_id"],
            namespace=row["namespace"],
            title=row["title"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            message_count=message_count,
            tool_suites=json.loads(row["tool_suites_json"] or "[]"),
            invoked_agents=json.loads(row["invoked_agents_json"] or "[]"),
            has_summary=bool(raw_summary),
        )

    @staticmethod
    def _row_to_message(row: sqlite3.Row) -> ThreadMessageRecord:
        meta: dict[str, Any] = json.loads(row["metadata_json"] or "{}")
        return ThreadMessageRecord(
            message_id=row["message_id"],
            thread_id=row["thread_id"],
            role=row["role"],
            content=row["content"],
            created_at=row["created_at"],
            mode=meta.get("mode"),
            routing_reasoning=meta.get("routing_reasoning"),
            invoked_agent=meta.get("invoked_agent"),
            tool_suite=meta.get("tool_suite"),
            agent_run=meta.get("agent_run"),
            agent_runs=meta.get("agent_runs", []),
            schema_repairs=int(meta.get("schema_repairs", 0) or 0),
            total_tokens=meta.get("total_tokens"),
            cache_read_tokens=meta.get("cache_read_tokens"),
            total_ai_credits=meta.get("total_ai_credits"),
            total_latency_ms=meta.get("total_latency_ms"),
            warnings=meta.get("warnings", []),
        )

    def _create_thread_sync(
        self, namespace: str, title: str | None, thread_id: str | None
    ) -> ChatThreadSummary:
        now = utc_now_iso()
        tid = thread_id or str(uuid.uuid4())
        resolved_title = (title or _DEFAULT_TITLE).strip() or _DEFAULT_TITLE
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO chat_threads (
                    thread_id, namespace, title, created_at, updated_at,
                    tool_suites_json, invoked_agents_json
                ) VALUES (?, ?, ?, ?, ?, '[]', '[]')
                """,
                (tid, namespace, resolved_title, now, now),
            )
            row = conn.execute(
                "SELECT * FROM chat_threads WHERE thread_id = ? AND namespace = ?",
                (tid, namespace),
            ).fetchone()
            count_row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM chat_messages WHERE thread_id = ?", (tid,)
            ).fetchone()
        return self._row_to_thread_summary(row, int(count_row["cnt"]))

    def _list_threads_sync(
        self, namespace: str, limit: int, search: str | None
    ) -> list[ChatThreadSummary]:
        with self._lock, self._connect() as conn:
            if search and search.strip():
                like = f"%{search.strip()}%"
                rows = conn.execute(
                    """
                    SELECT t.*, (SELECT COUNT(*) FROM chat_messages m
                                 WHERE m.thread_id = t.thread_id) AS msg_count
                    FROM chat_threads t
                    WHERE t.namespace = ? AND (t.title LIKE ? OR t.tool_suites_json LIKE ?)
                    ORDER BY t.updated_at DESC
                    LIMIT ?
                    """,
                    (namespace, like, like, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT t.*, (SELECT COUNT(*) FROM chat_messages m
                                 WHERE m.thread_id = t.thread_id) AS msg_count
                    FROM chat_threads t
                    WHERE t.namespace = ?
                    ORDER BY t.updated_at DESC
                    LIMIT ?
                    """,
                    (namespace, limit),
                ).fetchall()
        return [self._row_to_thread_summary(row, int(row["msg_count"])) for row in rows]

    def _get_thread_sync(self, namespace: str, thread_id: str) -> ChatThreadDetail | None:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM chat_threads WHERE thread_id = ? AND namespace = ?",
                (thread_id, namespace),
            ).fetchone()
            if row is None:
                return None
            msg_rows = conn.execute(
                "SELECT * FROM chat_messages WHERE thread_id = ? ORDER BY created_at ASC",
                (thread_id,),
            ).fetchall()
        messages = [self._row_to_message(r) for r in msg_rows]
        summary_meta = self._row_to_thread_summary(row, len(messages))
        raw_summary = dict(row).get("summary_json")
        parsed_summary = (
            ThreadSummaryRecord.model_validate(json.loads(raw_summary)) if raw_summary else None
        )
        return ChatThreadDetail(
            **summary_meta.model_dump(),
            summary=parsed_summary,
            messages=messages,
        )

    def _rename_thread_sync(
        self, namespace: str, thread_id: str, title: str
    ) -> ChatThreadSummary | None:
        now = utc_now_iso()
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                """
                UPDATE chat_threads SET title = ?, updated_at = ?
                WHERE thread_id = ? AND namespace = ?
                """,
                (title.strip() or _DEFAULT_TITLE, now, thread_id, namespace),
            )
            if cur.rowcount == 0:
                return None
            row = conn.execute(
                "SELECT * FROM chat_threads WHERE thread_id = ? AND namespace = ?",
                (thread_id, namespace),
            ).fetchone()
            cnt = conn.execute(
                "SELECT COUNT(*) AS c FROM chat_messages WHERE thread_id = ?", (thread_id,)
            ).fetchone()["c"]
        return self._row_to_thread_summary(row, int(cnt))

    def _delete_thread_sync(self, namespace: str, thread_id: str) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM chat_threads WHERE thread_id = ? AND namespace = ?",
                (thread_id, namespace),
            )
        return cur.rowcount > 0

    def _append_message_sync(
        self, namespace: str, message: ThreadMessageRecord
    ) -> ChatThreadSummary:
        now = utc_now_iso()
        metadata = message.model_dump(
            exclude={"message_id", "thread_id", "role", "content", "created_at"}
        )
        with self._lock, self._connect() as conn:
            existing = conn.execute(
                "SELECT * FROM chat_threads WHERE thread_id = ? AND namespace = ?",
                (message.thread_id, namespace),
            ).fetchone()
            if existing is None:
                initial_title = (
                    _derive_thread_title(message.content)
                    if message.role == "user"
                    else _DEFAULT_TITLE
                )
                conn.execute(
                    """
                    INSERT INTO chat_threads (
                        thread_id, namespace, title, created_at, updated_at,
                        tool_suites_json, invoked_agents_json
                    ) VALUES (?, ?, ?, ?, ?, '[]', '[]')
                    """,
                    (message.thread_id, namespace, initial_title, now, now),
                )
                suites: list[str] = []
                agents: list[str] = []
                current_title = initial_title
            else:
                suites = json.loads(existing["tool_suites_json"] or "[]")
                agents = json.loads(existing["invoked_agents_json"] or "[]")
                current_title = existing["title"]
                if current_title == _DEFAULT_TITLE and message.role == "user":
                    current_title = _derive_thread_title(message.content)

            if message.tool_suite and message.tool_suite not in suites:
                suites.append(message.tool_suite)
            if message.invoked_agent and message.invoked_agent not in agents:
                agents.append(message.invoked_agent)
            for run in message.agent_runs:
                r_suite = run.get("tool_suite")
                r_agent = run.get("agent_name")
                if isinstance(r_suite, str) and r_suite and r_suite not in suites:
                    suites.append(r_suite)
                if isinstance(r_agent, str) and r_agent and r_agent not in agents:
                    agents.append(r_agent)

            conn.execute(
                """
                INSERT INTO chat_messages (
                    message_id, thread_id, role, content, created_at, metadata_json
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    message.message_id,
                    message.thread_id,
                    message.role,
                    message.content,
                    message.created_at,
                    json.dumps(metadata, ensure_ascii=False),
                ),
            )
            conn.execute(
                """
                UPDATE chat_threads
                SET title = ?, updated_at = ?, tool_suites_json = ?, invoked_agents_json = ?
                WHERE thread_id = ? AND namespace = ?
                """,
                (
                    current_title,
                    now,
                    json.dumps(suites),
                    json.dumps(agents),
                    message.thread_id,
                    namespace,
                ),
            )
            row = conn.execute(
                "SELECT * FROM chat_threads WHERE thread_id = ? AND namespace = ?",
                (message.thread_id, namespace),
            ).fetchone()
            cnt = conn.execute(
                "SELECT COUNT(*) AS c FROM chat_messages WHERE thread_id = ?",
                (message.thread_id,),
            ).fetchone()["c"]
        return self._row_to_thread_summary(row, int(cnt))

    def _upsert_memory_sync(self, namespace: str, item: MemoryUpsertInput) -> MemoryRecord:
        now = utc_now_iso()
        normalized_key = item.memory_key.strip().lower().replace(" ", "_")
        with self._lock, self._connect() as conn:
            existing = conn.execute(
                "SELECT * FROM org_memories WHERE namespace = ? AND memory_key = ?",
                (namespace, normalized_key),
            ).fetchone()
            if existing is not None:
                memory_id = existing["memory_id"]
                created_at = existing["created_at"]
                conn.execute(
                    """
                    UPDATE org_memories
                    SET category = ?, content = ?, source_thread_id = COALESCE(?, source_thread_id),
                        source_agent = COALESCE(?, source_agent), confidence = ?, updated_at = ?
                    WHERE memory_id = ?
                    """,
                    (
                        item.category,
                        item.content.strip(),
                        item.source_thread_id,
                        item.source_agent,
                        item.confidence,
                        now,
                        memory_id,
                    ),
                )
                conn.execute("DELETE FROM org_memories_fts WHERE memory_id = ?", (memory_id,))
            else:
                memory_id = str(uuid.uuid4())
                created_at = now
                conn.execute(
                    """
                    INSERT INTO org_memories (
                        memory_id, namespace, memory_key, category, content,
                        source_thread_id, source_agent, confidence, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        memory_id,
                        namespace,
                        normalized_key,
                        item.category,
                        item.content.strip(),
                        item.source_thread_id,
                        item.source_agent,
                        item.confidence,
                        created_at,
                        now,
                    ),
                )
            conn.execute(
                """
                INSERT INTO org_memories_fts (memory_id, namespace, memory_key, category, content)
                VALUES (?, ?, ?, ?, ?)
                """,
                (memory_id, namespace, normalized_key, item.category, item.content.strip()),
            )
            row = conn.execute(
                "SELECT * FROM org_memories WHERE memory_id = ?", (memory_id,)
            ).fetchone()
        return MemoryRecord.model_validate(dict(row))

    def _list_memories_sync(
        self, namespace: str, category: MemoryCategory | None, limit: int
    ) -> list[MemoryRecord]:
        with self._lock, self._connect() as conn:
            if category is not None:
                rows = conn.execute(
                    """
                    SELECT * FROM org_memories
                    WHERE namespace = ? AND category = ?
                    ORDER BY updated_at DESC LIMIT ?
                    """,
                    (namespace, category, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT * FROM org_memories
                    WHERE namespace = ?
                    ORDER BY updated_at DESC LIMIT ?
                    """,
                    (namespace, limit),
                ).fetchall()
        return [MemoryRecord.model_validate(dict(r)) for r in rows]

    def _retrieve_relevant_sync(
        self, namespace: str, query: str, limit: int
    ) -> list[MemoryRecord]:
        """Hybrid retrieval: core preferences/profile facts + FTS5 BM25 query matches."""
        picked: dict[str, MemoryRecord] = {}
        with self._lock, self._connect() as conn:
            fts_query = _sanitize_fts_query(query)
            if fts_query:
                fts_rows = conn.execute(
                    """
                    SELECT m.*
                    FROM org_memories_fts f
                    JOIN org_memories m ON m.memory_id = f.memory_id
                    WHERE f.namespace = ? AND org_memories_fts MATCH ?
                    ORDER BY bm25(org_memories_fts)
                    LIMIT ?
                    """,
                    (namespace, fts_query, limit),
                ).fetchall()
                for row in fts_rows:
                    rec = MemoryRecord.model_validate(dict(row))
                    picked[rec.memory_id] = rec

            if len(picked) < limit:
                core_rows = conn.execute(
                    """
                    SELECT * FROM org_memories
                    WHERE namespace = ? AND category IN ('preference', 'semantic')
                    ORDER BY updated_at DESC
                    LIMIT ?
                    """,
                    (namespace, limit),
                ).fetchall()
                for row in core_rows:
                    if len(picked) >= limit:
                        break
                    rec = MemoryRecord.model_validate(dict(row))
                    picked.setdefault(rec.memory_id, rec)

            if len(picked) < limit:
                recent_rows = conn.execute(
                    """
                    SELECT * FROM org_memories
                    WHERE namespace = ?
                    ORDER BY updated_at DESC
                    LIMIT ?
                    """,
                    (namespace, limit),
                ).fetchall()
                for row in recent_rows:
                    if len(picked) >= limit:
                        break
                    rec = MemoryRecord.model_validate(dict(row))
                    picked.setdefault(rec.memory_id, rec)
        return list(picked.values())[:limit]

    def _delete_memory_sync(self, namespace: str, memory_id: str) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM org_memories WHERE memory_id = ? AND namespace = ?",
                (memory_id, namespace),
            )
            if cur.rowcount > 0:
                conn.execute("DELETE FROM org_memories_fts WHERE memory_id = ?", (memory_id,))
        return cur.rowcount > 0

    async def create_thread(
        self, *, namespace: str, title: str | None = None, thread_id: str | None = None
    ) -> ChatThreadSummary:
        return await asyncio.to_thread(self._create_thread_sync, namespace, title, thread_id)

    async def list_threads(
        self, *, namespace: str, limit: int = 50, search: str | None = None
    ) -> list[ChatThreadSummary]:
        return await asyncio.to_thread(self._list_threads_sync, namespace, limit, search)

    async def get_thread(self, *, namespace: str, thread_id: str) -> ChatThreadDetail | None:
        return await asyncio.to_thread(self._get_thread_sync, namespace, thread_id)

    async def rename_thread(
        self, *, namespace: str, thread_id: str, title: str
    ) -> ChatThreadSummary | None:
        return await asyncio.to_thread(self._rename_thread_sync, namespace, thread_id, title)

    async def delete_thread(self, *, namespace: str, thread_id: str) -> bool:
        return await asyncio.to_thread(self._delete_thread_sync, namespace, thread_id)

    def _save_thread_summary_sync(
        self, namespace: str, thread_id: str, summary: ThreadSummaryRecord
    ) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                """
                UPDATE chat_threads SET summary_json = ?
                WHERE thread_id = ? AND namespace = ?
                """,
                (summary.model_dump_json(), thread_id, namespace),
            )
        return cur.rowcount > 0

    async def append_message(
        self, *, namespace: str, message: ThreadMessageRecord
    ) -> ChatThreadSummary:
        return await asyncio.to_thread(self._append_message_sync, namespace, message)

    async def save_thread_summary(
        self, *, namespace: str, thread_id: str, summary: ThreadSummaryRecord
    ) -> bool:
        return await asyncio.to_thread(
            self._save_thread_summary_sync, namespace, thread_id, summary
        )

    async def upsert_memory(self, *, namespace: str, item: MemoryUpsertInput) -> MemoryRecord:
        return await asyncio.to_thread(self._upsert_memory_sync, namespace, item)

    async def list_memories(
        self,
        *,
        namespace: str,
        category: MemoryCategory | None = None,
        limit: int = 50,
    ) -> list[MemoryRecord]:
        return await asyncio.to_thread(self._list_memories_sync, namespace, category, limit)

    async def retrieve_relevant_memories(
        self, *, namespace: str, query: str, limit: int = 10
    ) -> list[MemoryRecord]:
        return await asyncio.to_thread(self._retrieve_relevant_sync, namespace, query, limit)

    async def delete_memory(self, *, namespace: str, memory_id: str) -> bool:
        return await asyncio.to_thread(self._delete_memory_sync, namespace, memory_id)
