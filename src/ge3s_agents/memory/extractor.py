"""LLM-driven CoALA long-term memory extractor with PII scrubbing and upsert hygiene."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from ge3s_agents.core.logging import get_logger
from ge3s_agents.core.security import scrub_pii
from ge3s_agents.llm.base import LLMProvider
from ge3s_agents.memory.schemas import MemoryCategory, MemoryRecord, MemoryUpsertInput
from ge3s_agents.memory.store import MemoryStore
from ge3s_agents.prompts import MEMORY_EXTRACTOR_PROMPT

logger = get_logger(__name__)


class _ExtractedMemoryItem(BaseModel):
    memory_key: str = Field(min_length=2, max_length=120)
    category: MemoryCategory
    content: str = Field(min_length=3, max_length=600)
    confidence: float = Field(default=0.9, ge=0.5, le=1.0)


class _MemoryExtractionBatch(BaseModel):
    memories: list[_ExtractedMemoryItem] = Field(default_factory=list, max_length=5)


class MemoryExtractor:
    """Extracts and upserts durable semantic, preference, and episodic sustainability facts."""

    def __init__(self, *, llm: LLMProvider, memory_store: MemoryStore) -> None:
        self._llm = llm
        self._store = memory_store

    async def extract_and_store(
        self,
        *,
        namespace: str,
        thread_id: str | None,
        user_message: str,
        assistant_reply: str,
        invoked_agent: str | None = None,
        agent_output: dict[str, Any] | None = None,
        agent_results: list[dict[str, Any]] | None = None,
    ) -> list[MemoryRecord]:
        """Extract durable facts from a completed turn without failing the user request."""
        try:
            existing = await self._store.list_memories(namespace=namespace, limit=25)
            existing_compact = [
                {
                    "memory_key": m.memory_key,
                    "category": m.category,
                    "content": m.content,
                }
                for m in existing
            ]
            clean_user, _ = scrub_pii(user_message)
            clean_reply, _ = scrub_pii(assistant_reply[:1600])
            fallback_results = (
                [{"agent_name": invoked_agent, "output": agent_output}] if agent_output else None
            )
            built = MEMORY_EXTRACTOR_PROMPT.build(
                dynamic_sections={
                    "existing_memories": existing_compact,
                    "user_input": clean_user,
                    "assistant_reply": clean_reply,
                    "invoked_agent": invoked_agent,
                    "agent_results": agent_results or fallback_results,
                }
            )
            result = await self._llm.generate_structured(
                system_prompt=built.system_prompt,
                user_prompt=built.user_prompt,
                response_model=_MemoryExtractionBatch,
                tier="fast",
                max_tokens=768,
                temperature=0.0,
                enable_cache=False,
            )
            saved: list[MemoryRecord] = []
            for candidate in result.parsed.memories:
                clean_content, _ = scrub_pii(candidate.content)
                record = await self._store.upsert_memory(
                    namespace=namespace,
                    item=MemoryUpsertInput(
                        memory_key=candidate.memory_key,
                        category=candidate.category,
                        content=clean_content,
                        confidence=candidate.confidence,
                        source_thread_id=thread_id,
                        source_agent=invoked_agent,
                    ),
                )
                saved.append(record)
            return saved
        except Exception as exc:
            logger.warning("memory_extraction_skipped", reason=str(exc))
            return []
