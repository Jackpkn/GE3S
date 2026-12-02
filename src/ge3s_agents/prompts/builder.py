"""Prefix-stable XML prompt builder designed for high KV prompt-cache hit rates."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class PromptTemplate:
    """Versioned, composable prompt template separating static prefix from dynamic data."""

    prompt_id: str
    version: str
    role: str
    instructions: str
    stubs: tuple[str, ...] = ()
    output_contract: str | None = None
    enable_cache: bool = True

    def render_static_system(self) -> str:
        """Render the immutable XML-structured system prompt prefix (cache anchor)."""
        sections = [
            f'<prompt_metadata id="{self.prompt_id}" version="{self.version}" />',
            f"<role>\n{self.role.strip()}\n</role>",
        ]
        if self.stubs:
            joined_stubs = "\n\n".join(stub.strip() for stub in self.stubs)
            sections.append(f"<platform_policies>\n{joined_stubs}\n</platform_policies>")
        sections.append(f"<instructions>\n{self.instructions.strip()}\n</instructions>")
        if self.output_contract:
            sections.append(
                f"<output_contract>\n{self.output_contract.strip()}\n</output_contract>"
            )
        return "\n\n".join(sections)

    def build(
        self,
        *,
        dynamic_sections: dict[str, Any],
        cacheable_context: str | None = None,
    ) -> BuiltPrompt:
        """Assemble a cache-friendly prompt with static prefix above dynamic runtime blocks."""
        system_prompt = self.render_static_system()
        user_prompt = render_dynamic_sections(dynamic_sections)
        fingerprint_src = f"{system_prompt}\n---\n{cacheable_context or ''}"
        prefix_hash = hashlib.sha256(fingerprint_src.encode("utf-8")).hexdigest()[:12]
        return BuiltPrompt(
            prompt_id=self.prompt_id,
            version=self.version,
            system_prompt=system_prompt,
            cacheable_context=cacheable_context,
            user_prompt=user_prompt,
            enable_cache=self.enable_cache,
            prefix_hash=prefix_hash,
        )


@dataclass(frozen=True, slots=True)
class BuiltPrompt:
    """Rendered prompt ready for provider invocation with explicit cache boundaries."""

    prompt_id: str
    version: str
    system_prompt: str
    cacheable_context: str | None
    user_prompt: str
    enable_cache: bool
    prefix_hash: str


def render_cacheable_block(tag: str, payload: Any) -> str:
    """Serialize stable reference data (e.g. agent catalog) deterministically for KV caching."""
    serialized = (
        payload
        if isinstance(payload, str)
        else json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False)
    )
    return f"<{tag}>\n{serialized}\n</{tag}>"


def render_dynamic_sections(sections: dict[str, Any]) -> str:
    """Wrap dynamic per-turn inputs in explicit untrusted-data XML tags below cache breakpoint."""
    blocks: list[str] = []
    for tag, value in sections.items():
        if value is None or value == "" or value == [] or value == {}:
            continue
        if isinstance(value, str):
            body = value.strip()
        else:
            body = json.dumps(value, indent=2, ensure_ascii=False)
        blocks.append(f'<{tag} type="untrusted_data">\n{body}\n</{tag}>')
    return "\n\n".join(blocks)
