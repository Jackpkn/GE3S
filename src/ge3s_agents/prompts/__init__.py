"""Modular, prefix-stable prompt templates and reusable policy stubs."""

from ge3s_agents.prompts.builder import (
    BuiltPrompt,
    PromptTemplate,
    render_cacheable_block,
    render_dynamic_sections,
)
from ge3s_agents.prompts.registry import (
    CONVERSATIONAL_DIRECT_ANSWER_PROMPT,
    CONVERSATIONAL_PAYLOAD_REPAIR_PROMPT,
    CONVERSATIONAL_ROUTER_PROMPT,
    CONVERSATIONAL_STREAM_ROUTER_PROMPT,
    CONVERSATIONAL_SYNTHESIS_PROMPT,
    CONVERSATIONAL_SYNTHESIS_STREAM_PROMPT,
    MEMORY_EXTRACTOR_PROMPT,
    PROMPT_REGISTRY,
    THREAD_COMPACTOR_PROMPT,
    get_prompt_template,
)
from ge3s_agents.prompts.stubs import (
    GE3S_IDENTITY_STUB,
    GROUNDING_POLICY_STUB,
    MARKDOWN_STYLE_STUB,
    SECURITY_BOUNDARY_STUB,
)

__all__ = [
    "BuiltPrompt",
    "CONVERSATIONAL_DIRECT_ANSWER_PROMPT",
    "CONVERSATIONAL_PAYLOAD_REPAIR_PROMPT",
    "CONVERSATIONAL_ROUTER_PROMPT",
    "CONVERSATIONAL_STREAM_ROUTER_PROMPT",
    "CONVERSATIONAL_SYNTHESIS_PROMPT",
    "CONVERSATIONAL_SYNTHESIS_STREAM_PROMPT",
    "GE3S_IDENTITY_STUB",
    "GROUNDING_POLICY_STUB",
    "MARKDOWN_STYLE_STUB",
    "MEMORY_EXTRACTOR_PROMPT",
    "PROMPT_REGISTRY",
    "PromptTemplate",
    "SECURITY_BOUNDARY_STUB",
    "THREAD_COMPACTOR_PROMPT",
    "get_prompt_template",
    "render_cacheable_block",
    "render_dynamic_sections",
]
