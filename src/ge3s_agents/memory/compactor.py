"""Evidence-preserving background context compactor for long GE3S chat threads."""

from __future__ import annotations

from pydantic import BaseModel, Field

from ge3s_agents.core.logging import get_logger
from ge3s_agents.llm.base import LLMProvider
from ge3s_agents.memory.schemas import ThreadMessageRecord, ThreadSummaryRecord
from ge3s_agents.memory.store import MemoryStore
from ge3s_agents.prompts import THREAD_COMPACTOR_PROMPT

logger = get_logger(__name__)

SLIDING_WINDOW_MESSAGES = 6
COMPACT_TRIGGER_MESSAGES = 10
MIN_NEW_MESSAGES_TO_COMPACT = 4


class _LLMCompactedSummary(BaseModel):
    session_goal: str = Field(min_length=3, max_length=400)
    verified_facts: list[str] = Field(default_factory=list, max_length=10)
    decisions: list[str] = Field(default_factory=list, max_length=6)
    open_items: list[str] = Field(default_factory=list, max_length=5)


def _compact_turn_payload(msg: ThreadMessageRecord) -> dict[str, object]:
    payload: dict[str, object] = {"role": msg.role, "content": msg.content[:1200]}
    runs = msg.agent_runs or ([msg.agent_run] if msg.agent_run else [])
    if runs:
        payload["agent_runs"] = [
            {
                "agent_name": r.get("agent_name"),
                "tool_suite": r.get("tool_suite"),
                "output": r.get("output"),
            }
            for r in runs
        ]
    return payload


class ThreadCompactor:
    """Compresses older turns into structured working summaries without deleting raw history."""

    def __init__(
        self,
        *,
        llm: LLMProvider,
        memory_store: MemoryStore,
        sliding_window: int = SLIDING_WINDOW_MESSAGES,
        trigger_messages: int = COMPACT_TRIGGER_MESSAGES,
    ) -> None:
        self._llm = llm
        self._store = memory_store
        self._sliding_window = sliding_window
        self._trigger_messages = trigger_messages

    async def compact_if_needed(
        self, *, namespace: str, thread_id: str
    ) -> ThreadSummaryRecord | None:
        """Compact older thread turns beyond the recent sliding window when threshold is met."""
        try:
            detail = await self._store.get_thread(namespace=namespace, thread_id=thread_id)
            if detail is None or len(detail.messages) < self._trigger_messages:
                return None

            already_compacted = (
                detail.summary.compacted_message_count if detail.summary is not None else 0
            )
            compact_end = len(detail.messages) - self._sliding_window
            if (compact_end - already_compacted) < MIN_NEW_MESSAGES_TO_COMPACT:
                return None

            older_slice = detail.messages[already_compacted:compact_end]
            built = THREAD_COMPACTOR_PROMPT.build(
                dynamic_sections={
                    "previous_summary": (
                        detail.summary.model_dump(exclude={"updated_at"})
                        if detail.summary
                        else None
                    ),
                    "turns_to_compact": [_compact_turn_payload(m) for m in older_slice],
                }
            )
            res = await self._llm.generate_structured(
                system_prompt=built.system_prompt,
                user_prompt=built.user_prompt,
                response_model=_LLMCompactedSummary,
                tier="fast",
                max_tokens=768,
                temperature=0.0,
                enable_cache=False,
            )
            updated_summary = ThreadSummaryRecord(
                session_goal=res.parsed.session_goal,
                verified_facts=res.parsed.verified_facts,
                decisions=res.parsed.decisions,
                open_items=res.parsed.open_items,
                compacted_message_count=compact_end,
            )
            await self._store.save_thread_summary(
                namespace=namespace, thread_id=thread_id, summary=updated_summary
            )
            logger.info(
                "thread_compacted",
                thread_id=thread_id,
                compacted_count=compact_end,
                total_messages=len(detail.messages),
            )
            return updated_summary
        except Exception as exc:
            logger.warning("thread_compaction_skipped", thread_id=thread_id, reason=str(exc))
            return None
