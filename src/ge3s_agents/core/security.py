"""API-key verification and PII scrubbing guardrails."""

from __future__ import annotations

import hashlib
import hmac
import re
from collections.abc import Sequence
from typing import Any

from ge3s_agents.core.exceptions import AuthenticationError

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(
    r"(?<!\w)(?:\+\d{1,3}[\s.-]?\(?\d{2,4}\)?[\s.-]?\d{3,4}[\s.-]?\d{3,4}"
    r"|\(\d{2,4}\)[\s.-]?\d{3,4}[\s.-]?\d{4})(?!\w)"
)
_EMIRATES_ID_RE = re.compile(r"\b784-\d{4}-\d{7}-\d\b")
_CARD_RE = re.compile(r"\b(?:\d{4}[ -]?){3}\d{4}\b")

_SENSITIVE_KEYS = frozenset(
    {
        "email",
        "phone",
        "mobile",
        "contact_name",
        "full_name",
        "employee_name",
        "ssn",
        "passport",
        "emirates_id",
        "password",
        "secret",
        "api_key",
        "token",
    }
)


def verify_api_key(provided_key: str | None, valid_keys: Sequence[str]) -> str:
    """Validate API key in constant time and return a safe audit fingerprint."""
    if not provided_key:
        raise AuthenticationError("Missing X-API-Key header.")

    for candidate in valid_keys:
        if hmac.compare_digest(provided_key, candidate):
            digest = hashlib.sha256(provided_key.encode("utf-8")).hexdigest()
            return f"key_{digest[:10]}"

    raise AuthenticationError("Invalid API key.")


def scrub_text(text: str) -> tuple[str, int]:
    """Redact direct PII patterns from text and return (cleaned_text, redaction_count)."""
    redactions = 0
    cleaned = text
    for pattern, token in (
        (_EMAIL_RE, "[REDACTED_EMAIL]"),
        (_EMIRATES_ID_RE, "[REDACTED_ID]"),
        (_CARD_RE, "[REDACTED_NUMBER]"),
        (_PHONE_RE, "[REDACTED_PHONE]"),
    ):
        cleaned, count = pattern.subn(token, cleaned)
        redactions += count
    return cleaned, redactions


def scrub_pii(payload: Any) -> tuple[Any, int]:
    """Recursively scrub PII fields and patterns from nested payloads."""
    if isinstance(payload, str):
        return scrub_text(payload)

    if isinstance(payload, list):
        total = 0
        items = []
        for item in payload:
            cleaned, count = scrub_pii(item)
            items.append(cleaned)
            total += count
        return items, total

    if isinstance(payload, dict):
        total = 0
        result: dict[str, Any] = {}
        for key, value in payload.items():
            if key.lower() in _SENSITIVE_KEYS and value is not None:
                result[key] = "[REDACTED_PII]"
                total += 1
            else:
                cleaned, count = scrub_pii(value)
                result[key] = cleaned
                total += count
        return result, total

    return payload, 0
