"""Reusable JSON-schema normalization and structured text extraction helpers."""

from __future__ import annotations

import json
from typing import Any

from pydantic import BaseModel


def deref_json_schema(node: Any, defs: dict[str, Any]) -> Any:
    """Inline Pydantic $defs/$ref and simplify nullable anyOf for Bedrock compatibility."""
    if isinstance(node, list):
        return [deref_json_schema(item, defs) for item in node]
    if not isinstance(node, dict):
        return node
    if "$ref" in node:
        ref_name = str(node["$ref"]).rsplit("/", maxsplit=1)[-1]
        resolved = defs.get(ref_name, {})
        merged = {k: v for k, v in node.items() if k != "$ref"}
        return deref_json_schema({**resolved, **merged}, defs)

    # Simplify Pydantic's `anyOf: [<schema>, {"type": "null"}]` into `<schema>`
    any_of = node.get("anyOf")
    if isinstance(any_of, list) and len(any_of) == 2:
        non_null = [item for item in any_of if item != {"type": "null"}]
        if len(non_null) == 1 and isinstance(non_null[0], dict):
            merged = {k: v for k, v in node.items() if k not in ("anyOf", "default")}
            return deref_json_schema({**non_null[0], **merged}, defs)

    return {k: deref_json_schema(v, defs) for k, v in node.items() if k != "$defs"}


def build_inlined_schema(response_model: type[BaseModel]) -> dict[str, Any]:
    """Generate a clean, self-contained JSON Schema dictionary for a Pydantic model."""
    raw = response_model.model_json_schema()
    return deref_json_schema(raw, raw.get("$defs", {}))


def extract_json_object(text: str) -> dict[str, Any]:
    """Extract the outermost JSON object from raw or fenced model text."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", maxsplit=1)[-1].rsplit("```", maxsplit=1)[0].strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end >= start:
        cleaned = cleaned[start : end + 1]
    return json.loads(cleaned)
