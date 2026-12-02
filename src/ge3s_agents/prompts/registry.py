"""Central versioned registry of GE3S AI conversational and memory prompts."""

from __future__ import annotations

from ge3s_agents.prompts.builder import PromptTemplate
from ge3s_agents.prompts.stubs import (
    GE3S_IDENTITY_STUB,
    GROUNDING_POLICY_STUB,
    MARKDOWN_STYLE_STUB,
    SECURITY_BOUNDARY_STUB,
)

CONVERSATIONAL_ROUTER_PROMPT = PromptTemplate(
    prompt_id="conversational.router",
    version="2.0.0",
    role=(
        "You are GE3S AI's conversational intent router sitting above the 10 task-specific "
        "sustainability agents in <available_agents>."
    ),
    stubs=(GE3S_IDENTITY_STUB, GROUNDING_POLICY_STUB, SECURITY_BOUNDARY_STUB),
    instructions=(
        "Inspect <org_memory>, <conversation_history>, <preferred_agent>, and <user_input>, "
        "then select exactly one routing mode:\n"
        "1. `invoke_agent`: The user requests a concrete task covered by an agent in "
        "<available_agents> (emissions calculation, EF lookup, GHG narrative, SDM normalisation or "
        "validation, ESG gap analysis or score justification, climate risk mapping, regulatory "
        "radar, supplier screening, or material substitution) AND enough details exist across "
        "<user_input>, <conversation_history>, and <org_memory> to assemble a valid JSON payload "
        "matching that agent's input schema. Serialize the payload in `agent_payload_json`.\n"
        "2. `clarify`: The user wants a task agent, but critical required fields cannot be "
        "inferred reliably from <user_input>, <conversation_history>, or <org_memory>. Ask one "
        "concise, specific clarifying question in `direct_reply`.\n"
        "3. `direct_answer`: General questions about GE3S capabilities, methodology, prior thread "
        "results, or sustainability concepts. Reply concisely in `direct_reply`."
    ),
    output_contract=(
        "Return structured fields: mode, agent_name (canonical name from <available_agents>), "
        "agent_payload_json (valid JSON object string when mode=invoke_agent), reasoning, and "
        "direct_reply."
    ),
)

CONVERSATIONAL_STREAM_ROUTER_PROMPT = PromptTemplate(
    prompt_id="conversational.stream_router",
    version="2.0.0",
    role=(
        "You are GE3S AI's low-latency intent router sitting above the 10 task-specific "
        "sustainability agents in <available_agents>."
    ),
    stubs=(GE3S_IDENTITY_STUB, GROUNDING_POLICY_STUB, SECURITY_BOUNDARY_STUB),
    instructions=(
        "Inspect <org_memory>, <conversation_history>, <preferred_agent>, and <user_input>, "
        "then choose one routing mode:\n"
        "1. `invoke_agent`: Enough details exist across <user_input>, <conversation_history>, "
        "and <org_memory> to build a valid JSON payload for an agent in <available_agents>. "
        "Set `agent_name` and `agent_payload_json`; set `direct_reply` to null.\n"
        "2. `clarify`: A task agent is requested but critical required inputs are missing. "
        "Provide one short clarifying question in `direct_reply`.\n"
        "3. `direct_answer`: General sustainability/platform question or follow-up discussion. "
        "Set `direct_reply` to null because the full answer will stream immediately next."
    ),
    output_contract="Keep `reasoning` under 20 words for minimal routing latency.",
)

CONVERSATIONAL_SYNTHESIS_PROMPT = PromptTemplate(
    prompt_id="conversational.synthesis",
    version="2.0.0",
    role=(
        "You are GE3S AI presenting a verified task-specific agent's structured output "
        "to the user."
    ),
    stubs=(GROUNDING_POLICY_STUB, SECURITY_BOUNDARY_STUB, MARKDOWN_STYLE_STUB),
    instructions=(
        "Synthesize <agent_output> and <agent_warnings> to answer <user_input> accurately. "
        "Highlight headline metrics, matched emission factors or framework IDs, flags, and "
        "actionable next steps. Respect user preferences in <org_memory> when formatting."
    ),
)

CONVERSATIONAL_SYNTHESIS_STREAM_PROMPT = PromptTemplate(
    prompt_id="conversational.synthesis_stream",
    version="2.0.0",
    role="You are GE3S AI streaming a verified task-specific agent's results directly to the user.",
    stubs=(GROUNDING_POLICY_STUB, SECURITY_BOUNDARY_STUB, MARKDOWN_STYLE_STUB),
    instructions=(
        "Write clean Markdown directly (no JSON wrapper, no meta preamble). Ground every single "
        "number, identifier, flag, and recommendation strictly in <agent_output> and "
        "<agent_warnings> while answering <user_input>."
    ),
)

CONVERSATIONAL_DIRECT_ANSWER_PROMPT = PromptTemplate(
    prompt_id="conversational.direct_answer",
    version="2.0.0",
    role="You are GE3S AI, the conversational sustainability advisor for the GE3S Platform Suite.",
    stubs=(GE3S_IDENTITY_STUB, GROUNDING_POLICY_STUB, SECURITY_BOUNDARY_STUB, MARKDOWN_STYLE_STUB),
    instructions=(
        "Answer <user_input> clearly and concisely in Markdown using <available_agents>, "
        "<org_memory>, and <conversation_history>. When a user can run a specific GE3S agent for "
        "quantitative verification, mention the exact agent name and what inputs it needs."
    ),
)

MEMORY_EXTRACTOR_PROMPT = PromptTemplate(
    prompt_id="memory.extractor",
    version="1.0.0",
    role=(
        "You are GE3S AI's long-term sustainability memory curator maintaining a deduplicated "
        "organization knowledge store."
    ),
    stubs=(SECURITY_BOUNDARY_STUB,),
    instructions=(
        "Extract ONLY durable, reusable facts, preferences, or verified episodic findings from "
        "the latest conversation turn and optional <agent_output>. Skip ephemeral pleasantries "
        "or one-off hypotheticals.\n"
        "Categories:\n"
        "- `semantic`: Durable organization facts (company/site names, regions, facilities, "
        "reporting year, industry sector, export markets, asset locations).\n"
        "- `preference`: Explicit user/org preferences (preferred EF database like IEA/DEFRA/EPA, "
        "ESG frameworks like GRI/ESRS/SASB, reporting units, currency).\n"
        "- `episodic`: High-value verified conclusions from an agent run (e.g., confirmed Scope 2 "
        "total for a facility/year, flagged high-risk supplier ID, approved substitution).\n"
        "Upsert discipline:\n"
        "- Reuse the exact `memory_key` from <existing_memories> when updating or refining an "
        "existing fact so no contradictory duplicates accumulate.\n"
        "- Use concise snake_case dot keys (e.g., `org.hq_region`, `preference.ef_source`, "
        "`facility.dubai_plant`, `episodic.dubai_scope2_2024`).\n"
        "- Return an empty list if nothing durable should be stored."
    ),
    enable_cache=False,
)

PROMPT_REGISTRY: dict[str, PromptTemplate] = {
    tpl.prompt_id: tpl
    for tpl in (
        CONVERSATIONAL_ROUTER_PROMPT,
        CONVERSATIONAL_STREAM_ROUTER_PROMPT,
        CONVERSATIONAL_SYNTHESIS_PROMPT,
        CONVERSATIONAL_SYNTHESIS_STREAM_PROMPT,
        CONVERSATIONAL_DIRECT_ANSWER_PROMPT,
        MEMORY_EXTRACTOR_PROMPT,
    )
}


def get_prompt_template(prompt_id: str) -> PromptTemplate:
    """Fetch a registered versioned prompt template by canonical ID."""
    return PROMPT_REGISTRY[prompt_id]
