"""Groq vision client (OpenAI-compatible chat completions, strict JSON schema).

Security:
* the key comes only from ``settings.groq_api_key`` (env ``GROQ_API_KEY``);
  it is sent in the Authorization header to the fixed Groq host and is never
  logged, returned or included in exception messages;
* the endpoint is a constant: no user input reaches the URL (no SSRF);
* only the JPEG pixels and the generic prompt are sent.
"""
from __future__ import annotations

import base64
import hashlib
import json
import logging
import re
import socket
import time
import urllib.error
import urllib.request

from pydantic import ValidationError

from . import prompt
from .provider import (
    AuthenticationFailed,
    InvalidResponse,
    ProviderCall,
    ProviderUnavailable,
    RateLimited,
    RequestRejected,
)
from .schemas import ModelAnswer

logger = logging.getLogger("residia.ai.groq")

ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"
_DURATION = re.compile(r"(?:(\d+(?:\.\d+)?)h)?(?:(\d+(?:\.\d+)?)m(?!s))?(?:(\d+(?:\.\d+)?)s)?(?:(\d+(?:\.\d+)?)ms)?$")


_ORG = re.compile(r"\borg_[A-Za-z0-9]+")
_KEY = re.compile(r"\bgsk_[A-Za-z0-9]+")


def redact(text: str) -> str:
    """Provider messages may name the organisation (or, defensively, a key): never store them."""
    return _KEY.sub("gsk_***", _ORG.sub("org_***", text or ""))


def parse_duration(value: str | None) -> float | None:
    """Groq reset headers look like ``2m59.56s``, ``7.66s`` or ``120ms``."""
    if not value:
        return None
    value = value.strip()
    try:
        return float(value)
    except ValueError:
        pass
    match = _DURATION.fullmatch(value)
    if not match or not any(match.groups()):
        return None
    h, m, s, ms = (float(g) if g else 0.0 for g in match.groups())
    return h * 3600 + m * 60 + s + ms / 1000


def rate_snapshot(headers) -> dict:
    """Keep the documented rate-limit headers only (RPD and TPM per Groq docs)."""
    if headers is None:
        return {}
    get = headers.get

    def number(name):
        raw = get(name)
        try:
            return int(float(raw)) if raw is not None else None
        except ValueError:
            return None

    return {
        "limit_requests_day": number("x-ratelimit-limit-requests"),
        "remaining_requests_day": number("x-ratelimit-remaining-requests"),
        "reset_requests_s": parse_duration(get("x-ratelimit-reset-requests")),
        "limit_tokens_minute": number("x-ratelimit-limit-tokens"),
        "remaining_tokens_minute": number("x-ratelimit-remaining-tokens"),
        "reset_tokens_s": parse_duration(get("x-ratelimit-reset-tokens")),
        "retry_after_s": parse_duration(get("retry-after")),
    }


class GroqVisionProvider:
    name = "groq"

    def __init__(self, api_key: str, model: str, timeout_s: float = 60.0, max_completion_tokens: int = 1200,
                 opener=None, reasoning_effort: str = "", reference: bytes | None = None):
        self._key = api_key
        self.model = model
        # "" omits the parameter (provider default). Any other value asks the model to
        # reason before answering; the reasoning is hidden (JSON mode requires it) and never stored.
        self.reasoning_effort = reasoning_effort
        # Optional few-shot reference sheet (one labelled example per class, JPEG).
        self.reference = reference
        self._reference_tag = hashlib.sha256(reference).hexdigest()[:12] if reference else ""
        self.timeout_s = timeout_s
        self.max_completion_tokens = max_completion_tokens
        self._open = opener or urllib.request.urlopen

    @property
    def variant(self) -> str:
        """Model plus reasoning setting: part of the cache key and of every stored result."""
        out = f"{self.model}+reasoning-{self.reasoning_effort}" if self.reasoning_effort else self.model
        return f"{out}+ref-{self._reference_tag}" if self.reference else out

    def __repr__(self):  # never expose the key through repr()/logging
        return f"GroqVisionProvider(model={self.model!r})"

    def _payload(self, jpeg: bytes, tile: bool) -> bytes:
        image = "data:image/jpeg;base64," + base64.b64encode(jpeg).decode()
        body = {
            "model": self.model,
            "temperature": 0,
            "max_completion_tokens": self.max_completion_tokens,
            "messages": [
                {"role": "system", "content": prompt.SYSTEM},
                {"role": "user", "content": self._reference_content() + [
                    {"type": "text", "text": prompt.USER_TILE if tile else prompt.USER_FULL},
                    {"type": "image_url", "image_url": {"url": image}},
                ]},
            ],
            "response_format": {"type": "json_schema", "json_schema": {
                "name": "facade_analysis", "strict": True, "schema": prompt.SCHEMA}},
        }
        if self.reasoning_effort:
            body["reasoning_effort"] = self.reasoning_effort
            body["reasoning_format"] = "hidden"
        return json.dumps(body).encode()

    def _reference_content(self) -> list:
        if not self.reference:
            return []
        return [{"type": "text", "text": prompt.REFERENCE_INTRO},
                {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(self.reference).decode()}}]

    def analyze(self, jpeg: bytes, *, tile: bool = False) -> ProviderCall:
        if not self._key:
            raise AuthenticationFailed("GROQ_API_KEY n’est pas configurée.")
        request = urllib.request.Request(ENDPOINT, data=self._payload(jpeg, tile), method="POST", headers={
            "Authorization": f"Bearer {self._key}",
            "Content-Type": "application/json",
            "User-Agent": "appdrone-backend",
        })
        started = time.monotonic()
        try:
            response = self._open(request, timeout=self.timeout_s)
            with response:
                raw = response.read()
                rate = rate_snapshot(response.headers)
        except urllib.error.HTTPError as exc:
            rate = rate_snapshot(exc.headers)
            self._raise_http(exc.code, rate, exc)
        except (TimeoutError, socket.timeout) as exc:
            raise ProviderUnavailable("Délai dépassé en attendant Groq.") from exc
        except (urllib.error.URLError, ConnectionError, OSError) as exc:
            raise ProviderUnavailable(f"Groq injoignable ({type(exc).__name__}).") from exc
        latency = int((time.monotonic() - started) * 1000)
        return self._parse(raw, rate, latency)

    @staticmethod
    def _raise_http(code: int, rate: dict, exc: Exception):
        detail = ""
        try:  # Groq error bodies carry a short message; keep 200 characters max.
            detail = redact(json.loads(exc.read() or b"{}").get("error", {}).get("message", ""))[:200]
        except (ValueError, AttributeError, OSError):
            pass
        if code == 429:
            wait = rate.get("retry_after_s") or rate.get("reset_tokens_s") or 60.0
            raise RateLimited(f"Quota Groq atteint (HTTP 429). {detail}".strip(), retry_after_s=wait) from exc
        if code in (401, 403):
            raise AuthenticationFailed(f"Accès refusé par Groq (HTTP {code}).") from exc
        if code >= 500:
            raise ProviderUnavailable(f"Groq indisponible (HTTP {code}).") from exc
        raise RequestRejected(f"Requête refusée par Groq (HTTP {code}). {detail}".strip()) from exc

    def _parse(self, raw: bytes, rate: dict, latency: int) -> ProviderCall:
        try:
            data = json.loads(raw)
            message = data["choices"][0]["message"]
            content = message.get("content")
            if not content:
                raise InvalidResponse("Réponse vide du modèle.")
            answer = ModelAnswer.model_validate_json(content)
        except InvalidResponse:
            raise
        except (ValueError, KeyError, IndexError, TypeError, ValidationError) as exc:
            # Only the error type is kept: the content may be long and is not trusted.
            raise InvalidResponse(f"Réponse du modèle non conforme au schéma ({type(exc).__name__}).") from exc
        usage = data.get("usage") or {}
        return ProviderCall(answer=answer, prompt_tokens=int(usage.get("prompt_tokens") or 0),
                            completion_tokens=int(usage.get("completion_tokens") or 0),
                            latency_ms=latency, rate=rate)
