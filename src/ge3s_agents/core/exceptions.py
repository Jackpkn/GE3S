"""Typed domain, security, and provider exceptions."""

from __future__ import annotations


class GE3SAgentError(Exception):
    """Base error with HTTP status mapping and machine-readable code."""

    status_code: int = 500
    error_code: str = "internal_error"

    def __init__(self, message: str, *, details: dict[str, object] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


class AuthenticationError(GE3SAgentError):
    status_code = 401
    error_code = "authentication_failed"


class AgentNotFoundError(GE3SAgentError):
    status_code = 404
    error_code = "agent_not_found"


class ValidationFailedError(GE3SAgentError):
    status_code = 422
    error_code = "validation_failed"


class ProviderTransientError(GE3SAgentError):
    """Retryable upstream LLM outage, timeout, or throttling error."""

    status_code = 503
    error_code = "provider_transient_error"


class ProviderConfigError(GE3SAgentError):
    """Non-retryable provider misconfiguration, auth, or model access error."""

    status_code = 502
    error_code = "provider_configuration_error"
