"""Client-side rate limiting for the free Groq tier.

The gate never tries to get around a provider limit: it keeps the request
rate *below* the configured ceilings, and when the provider says to wait
(HTTP 429, ``retry-after``, remaining tokens/requests at zero) every task waits.

Limits handled:
* requests per minute (sliding 60 s window);
* tokens per minute: each request reserves its *billed* cost
  (image tokens + prompt + max completion) before it is sent;
* requests per day: counted in the database (``ai_provider_usage``) so that a
  backend restart does not reset the counter;
* provider-imposed pauses (``blocked_until``).
"""
from __future__ import annotations

import threading
import time
from collections import deque
from datetime import datetime, timedelta, timezone


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def next_utc_midnight(now: datetime | None = None) -> datetime:
    now = now or utcnow()
    return datetime(now.year, now.month, now.day) + timedelta(days=1)


class QuotaGate:
    def __init__(self, requests_per_minute: int, tokens_per_minute: int, clock=time.monotonic):
        self.rpm = requests_per_minute
        self.tpm = tokens_per_minute
        self._clock = clock
        self._lock = threading.Lock()
        self._requests: deque[float] = deque()
        self._tokens: deque[tuple[float, int]] = deque()
        self._blocked_until = 0.0
        self.block_reason = ""

    def _trim(self, now: float):
        while self._requests and now - self._requests[0] >= 60:
            self._requests.popleft()
        while self._tokens and now - self._tokens[0][0] >= 60:
            self._tokens.popleft()

    def reserve(self, cost: int) -> float:
        """0 when the request may be sent now (and is recorded); otherwise seconds to wait."""
        if cost > self.tpm:
            raise ValueError("a single request exceeds the tokens-per-minute ceiling")
        with self._lock:
            now = self._clock()
            if now < self._blocked_until:
                return self._blocked_until - now
            self._trim(now)
            waits = []
            if len(self._requests) >= self.rpm:
                waits.append(60 - (now - self._requests[0]))
            used = sum(c for _, c in self._tokens)
            if used + cost > self.tpm:
                # Wait until enough old reservations leave the window.
                freed, needed = 0, used + cost - self.tpm
                for stamp, c in self._tokens:
                    freed += c
                    if freed >= needed:
                        waits.append(60 - (now - stamp))
                        break
            if waits:
                return max(0.05, max(waits))
            self._requests.append(now)
            self._tokens.append((now, cost))
            return 0.0

    def block(self, seconds: float, reason: str):
        with self._lock:
            until = self._clock() + max(0.0, seconds)
            if until > self._blocked_until:
                self._blocked_until = until
                self.block_reason = reason

    def observe(self, rate: dict, next_cost: int):
        """Apply the provider's rate headers after a response."""
        remaining_tokens = rate.get("remaining_tokens_minute")
        if remaining_tokens is not None and remaining_tokens < next_cost and rate.get("reset_tokens_s"):
            self.block(rate["reset_tokens_s"], "quota de jetons par minute du fournisseur")
        if rate.get("remaining_requests_day") == 0 and rate.get("reset_requests_s"):
            self.block(rate["reset_requests_s"], "quota de requêtes journalier du fournisseur")

    def blocked_for(self) -> float:
        with self._lock:
            return max(0.0, self._blocked_until - self._clock())

    def snapshot(self) -> dict:
        with self._lock:
            now = self._clock()
            self._trim(now)
            return {"requests_last_minute": len(self._requests),
                    "tokens_reserved_last_minute": sum(c for _, c in self._tokens),
                    "requests_per_minute_limit": self.rpm, "tokens_per_minute_limit": self.tpm,
                    "blocked_for_s": round(max(0.0, self._blocked_until - now), 1),
                    "block_reason": self.block_reason if self._blocked_until > now else ""}


def backoff_seconds(attempt: int, base: float = 5.0, cap: float = 300.0) -> float:
    """Bounded exponential backoff: 5, 10, 20, 40 … seconds, never above ``cap``."""
    return min(cap, base * (2 ** max(0, attempt - 1)))
