"""Provider-neutral interface of the vision analysis.

Business logic (queue, cache, review, anomalies) depends only on this module.
Replacing Groq means writing another ``VisionProvider``; nothing else changes.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from .schemas import ModelAnswer


class ProviderError(Exception):
    """Base class. ``retryable`` tells the queue whether a new attempt makes sense."""

    retryable = False
    code = "provider_error"

    def __init__(self, message: str, *, retry_after_s: float | None = None):
        super().__init__(message)
        self.retry_after_s = retry_after_s


class RateLimited(ProviderError):
    """HTTP 429 or local quota reached: wait, do not count as a failed attempt."""

    retryable = True
    code = "rate_limited"


class AuthenticationFailed(ProviderError):
    """HTTP 401/403: the key is missing, invalid or not allowed for the model."""

    code = "auth_failed"


class ProviderUnavailable(ProviderError):
    """HTTP 5xx, timeout or network error."""

    retryable = True
    code = "unavailable"


class InvalidResponse(ProviderError):
    """The model answered, but not with a valid ``ModelAnswer``."""

    retryable = True
    code = "invalid_response"


class RequestRejected(ProviderError):
    """HTTP 400/404/413/422: the request itself is wrong (image too large, model gone…)."""

    code = "request_rejected"


@dataclass
class ProviderCall:
    answer: ModelAnswer
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_ms: int = 0
    rate: dict = field(default_factory=dict)


class VisionProvider(Protocol):
    name: str
    model: str

    def analyze(self, jpeg: bytes, *, tile: bool) -> ProviderCall: ...
