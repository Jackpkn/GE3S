"""Unit tests for modular prompt stubs, cache prefix stability, and provider caching."""

from __future__ import annotations

from ge3s_agents.llm.anthropic_client import build_anthropic_system_blocks
from ge3s_agents.llm.base import TokenUsage
from ge3s_agents.llm.bedrock import (
    build_bedrock_system_blocks,
    supports_explicit_cache_point,
)
from ge3s_agents.llm.pricing import estimate_cost_usd
from ge3s_agents.prompts import (
    CONVERSATIONAL_ROUTER_PROMPT,
    render_cacheable_block,
)


def test_prompt_prefix_remains_bit_identical_across_dynamic_memory_and_inputs() -> None:
    catalog = render_cacheable_block(
        "available_agents",
        [{"name": "ghg.emission_factor_selector", "tool_suite": "GHG Accounting"}],
    )
    first = CONVERSATIONAL_ROUTER_PROMPT.build(
        cacheable_context=catalog,
        dynamic_sections={
            "org_memory": [{"key": "org.region", "content": "UAE"}],
            "user_input": "Calculate Scope 2 for 120 MWh electricity.",
        },
    )
    second = CONVERSATIONAL_ROUTER_PROMPT.build(
        cacheable_context=catalog,
        dynamic_sections={
            "org_memory": [{"key": "org.region", "content": "EU"}],
            "conversation_history": [{"role": "user", "content": "Earlier turn"}],
            "user_input": "Screen supplier SUP-002 for compliance risk.",
        },
    )

    assert first.system_prompt == second.system_prompt
    assert first.cacheable_context == second.cacheable_context
    assert first.prefix_hash == second.prefix_hash
    assert '<org_memory type="untrusted_data">' in first.user_prompt
    assert '<user_input type="untrusted_data">' in first.user_prompt
    assert "Prompt-injection and data-isolation boundary" in first.system_prompt
    assert "120 MWh" not in first.system_prompt


def test_anthropic_system_blocks_place_cache_control_on_final_static_block() -> None:
    blocks = build_anthropic_system_blocks(
        "Static system rules",
        "<available_agents>[...]</available_agents>",
        enable_cache=True,
    )
    assert len(blocks) == 2
    assert "cache_control" not in blocks[0]
    assert blocks[1]["cache_control"] == {"type": "ephemeral"}

    uncached = build_anthropic_system_blocks("Rules", None, enable_cache=False)
    assert len(uncached) == 1
    assert "cache_control" not in uncached[0]


def test_bedrock_cache_point_only_attached_for_supported_model_families() -> None:
    assert supports_explicit_cache_point("global.anthropic.claude-sonnet-4-6") is True
    assert supports_explicit_cache_point("apac.amazon.nova-pro-v1:0") is True
    assert supports_explicit_cache_point("openai.gpt-oss-120b-1:0") is False

    claude_blocks = build_bedrock_system_blocks(
        "global.anthropic.claude-sonnet-4-6",
        "Static rules",
        "<available_agents>[]</available_agents>",
        enable_cache=True,
    )
    assert claude_blocks[-1] == {"cachePoint": {"type": "default"}}

    oss_blocks = build_bedrock_system_blocks(
        "openai.gpt-oss-120b-1:0",
        "Static rules",
        "<available_agents>[]</available_agents>",
        enable_cache=True,
    )
    assert all("cachePoint" not in blk for blk in oss_blocks)
    assert len(oss_blocks) == 2


def test_pricing_applies_prompt_cache_read_discount_and_write_multiplier() -> None:
    fresh_cost = estimate_cost_usd(
        "claude-sonnet-4-6",
        TokenUsage(input_tokens=100_000, output_tokens=0),
    )
    cached_cost = estimate_cost_usd(
        "claude-sonnet-4-6",
        TokenUsage(input_tokens=0, cache_read_tokens=100_000, output_tokens=0),
    )
    write_cost = estimate_cost_usd(
        "claude-sonnet-4-6",
        TokenUsage(input_tokens=0, cache_write_tokens=100_000, output_tokens=0),
    )
    assert round(cached_cost / fresh_cost, 2) == 0.10
    assert round(write_cost / fresh_cost, 2) == 1.25
