"""Gemini credential manager with project-aware quota handling.

Google applies Gemini rate limits per PROJECT, not per key. Keys are grouped into project buckets; keys with an
unknown project share one 'default' bucket. A 429 cools down the whole bucket, so another key of the same
project is never tried. Rotation to another key only helps for credential faults, or for a genuinely different
configured project. This is resilience, not quota circumvention.

Pacing: requests in one project are spaced by `min_interval` seconds and capped per rolling minute and per day.
The day follows Google's quota reset (midnight Pacific) and the count survives restarts.
"""
from __future__ import annotations

import json
import random
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

QUOTA_ZONE = ZoneInfo("America/Los_Angeles")


def quota_day() -> date:
    return datetime.now(QUOTA_ZONE).date()


def next_quota_reset() -> str:
    midnight = datetime.combine(quota_day() + timedelta(days=1), datetime.min.time(), tzinfo=QUOTA_ZONE)
    return midnight.astimezone(timezone.utc).isoformat()


class AllCredentialsUnavailable(RuntimeError):
    def __init__(self, reason: str, retry_after: float | None = None):
        super().__init__(reason)
        self.reason = reason
        self.retry_after = retry_after


@dataclass
class Credential:
    alias: str
    key: str = field(repr=False)  # never printed
    project: str = "default"
    invalid: bool = False
    successes: int = 0
    failures: int = 0
    last_error: str | None = None


@dataclass
class ProjectBucket:
    name: str
    cooldown_until: float = 0.0
    consecutive_429: int = 0
    recent: deque = field(default_factory=deque)  # request timestamps (rolling minute)
    tokens: deque = field(default_factory=deque)  # (timestamp, estimated input tokens) in the rolling minute
    day: date | None = None
    day_count: int = 0
    day_exhausted: bool = False  # Google itself reported the daily quota as used up
    last_request: float | None = None


class KeyManager:
    def __init__(self, keys: list[tuple[str, str, str]], rpm_limit: int = 5, daily_budget: int = 200,
                 base_cooldown: float = 20.0, max_cooldown: float = 300.0,
                 clock: Callable[[], float] = time.monotonic, today: Callable[[], date] | None = None,
                 jitter: Callable[[], float] = random.random, min_interval: float = 0.0,
                 sleep: Callable[[float], None] = time.sleep, state_path: Path | None = None,
                 tpm_limit: int = 0):
        self.credentials = [Credential(a, k, p or "default") for a, k, p in keys]
        self.buckets = {c.project: ProjectBucket(c.project) for c in self.credentials}
        self.rpm_limit = rpm_limit
        self.daily_budget = daily_budget
        self.base_cooldown = base_cooldown
        self.max_cooldown = max_cooldown
        self._clock = clock
        self._today = today or quota_day
        self.min_interval = min_interval
        self.tpm_limit = tpm_limit  # 0 = not limited
        self._sleep = sleep
        self._state_path = state_path
        self._jitter = jitter
        self._next = 0
        self._lock = threading.Lock()
        self._load_state()

    def _load_state(self) -> None:
        if not self._state_path or not self._state_path.exists():
            return
        try:
            saved = json.loads(self._state_path.read_text(encoding="utf-8"))
            if saved["day"] != self._today().isoformat():
                return
            for name, entry in saved["projects"].items():
                if name in self.buckets:
                    b = self.buckets[name]
                    b.day, b.day_count = self._today(), int(entry["count"])
                    b.day_exhausted = bool(entry["exhausted"])
        except (OSError, ValueError, KeyError, TypeError):
            return  # an unreadable counter file only costs the restored count

    def _save_state(self) -> None:
        if not self._state_path:
            return
        today = self._today()
        data = {"day": today.isoformat(), "projects": {
            b.name: {"count": b.day_count, "exhausted": b.day_exhausted}
            for b in self.buckets.values() if b.day == today}}
        try:
            self._state_path.parent.mkdir(parents=True, exist_ok=True)
            self._state_path.write_text(json.dumps(data), encoding="utf-8")
        except OSError:
            pass

    @property
    def configured(self) -> bool:
        return bool(self.credentials)

    def _bucket_block(self, b: ProjectBucket, now: float) -> tuple[str, float] | None:
        """Why the project cannot be used. Spacing between requests is handled separately (it is not an outage)."""
        if b.day != self._today():
            b.day, b.day_count, b.day_exhausted = self._today(), 0, False
        if b.day_exhausted:
            return "daily quota used up (resets at midnight Pacific time)", 3600.0
        if now < b.cooldown_until:
            return "cooling down after a rate limit", b.cooldown_until - now
        if b.day_count >= self.daily_budget:
            return "local daily request budget reached", 3600.0
        while b.recent and now - b.recent[0] >= 60:
            b.recent.popleft()
        if len(b.recent) >= self.rpm_limit:
            return "local per-minute limit reached", 60 - (now - b.recent[0])
        return None

    def acquire(self, exclude_aliases: set[str] | None = None, max_wait: float = 0.0, tokens: int = 0,
                on_wait: Callable[[float, str], None] | None = None) -> Credential:
        """Round-robin over usable credentials; reserves one request slot. Waits up to `max_wait` seconds for it."""
        exclude = exclude_aliases or set()
        deadline = self._clock() + max_wait
        while True:
            with self._lock:
                cred, reason, retry = self._try_acquire(exclude, tokens)
            if cred:
                return cred
            # 1 ms tolerance so floating-point rounding cannot turn "due now" into a refusal
            if retry is None or self._clock() + retry > deadline + 0.001:
                raise AllCredentialsUnavailable(reason, None if retry is None else round(retry, 1))
            if on_wait and retry >= 0.5:
                on_wait(round(retry, 1), reason)
            self._sleep(retry + 0.01)

    def _try_acquire(self, exclude: set[str], tokens: int = 0) -> tuple[Credential | None, str, float | None]:
        if not self.credentials:
            return None, "No Gemini API keys are configured.", None
        now = self._clock()
        blocks: list[tuple[str, float]] = []
        n = len(self.credentials)
        for offset in range(n):
            c = self.credentials[(self._next + offset) % n]
            if c.invalid or c.alias in exclude:
                continue
            b = self.buckets[c.project]
            block = self._bucket_block(b, now)
            if not block and b.last_request is not None and now - b.last_request < self.min_interval - 0.001:
                block = "waiting between requests", self.min_interval - (now - b.last_request)
            if not block and self.tpm_limit:
                while b.tokens and now - b.tokens[0][0] >= 60:
                    b.tokens.popleft()
                # a single oversized request is allowed through on an empty window: waiting would never help
                if b.tokens and sum(t for _, t in b.tokens) + tokens > self.tpm_limit:
                    block = "local tokens-per-minute limit reached", 60 - (now - b.tokens[0][0])
            if block:
                blocks.append(block)
                continue
            self._next = (self._next + offset + 1) % n
            b.recent.append(now)
            if tokens:
                b.tokens.append((now, tokens))
            b.last_request = now
            b.day_count += 1
            self._save_state()
            return c, "", 0.0
        if blocks:
            reason, retry = min(blocks, key=lambda x: x[1])
            return None, f"Gemini unavailable: {reason}.", retry
        return None, "No usable Gemini credential (all invalid or already tried).", None

    def report_success(self, cred: Credential) -> None:
        with self._lock:
            cred.successes += 1
            cred.last_error = None
            self.buckets[cred.project].consecutive_429 = 0

    def report_rate_limited(self, cred: Credential, retry_after: float | None = None) -> float:
        with self._lock:
            b = self.buckets[cred.project]
            b.consecutive_429 += 1
            backoff = min(self.max_cooldown, self.base_cooldown * (2 ** (b.consecutive_429 - 1)))
            backoff += backoff * 0.25 * self._jitter()
            wait = max(backoff, retry_after or 0.0)
            b.cooldown_until = max(b.cooldown_until, self._clock() + wait)
            cred.failures += 1
            cred.last_error = "rate_limited"
            return wait

    def report_daily_exhausted(self, cred: Credential) -> None:
        with self._lock:
            b = self.buckets[cred.project]
            self._bucket_block(b, self._clock())  # roll the day over first
            b.day_exhausted = True
            cred.failures += 1
            cred.last_error = "daily_quota_exhausted"
            self._save_state()

    def report_invalid(self, cred: Credential) -> None:
        with self._lock:
            cred.invalid = True
            cred.failures += 1
            cred.last_error = "invalid_or_revoked"

    def report_failure(self, cred: Credential, kind: str) -> None:
        with self._lock:
            cred.failures += 1
            cred.last_error = kind

    def status(self) -> dict:
        """Safe to expose: aliases and counters only, never key material."""
        with self._lock:
            now = self._clock()
            today = self._today()
            waits = [max(0.0, self.min_interval - (now - b.last_request)) if b.last_request is not None else 0.0
                     for b in self.buckets.values()]
            return {
                "rpm_limit": self.rpm_limit, "min_interval_seconds": self.min_interval,
                "next_request_in_seconds": round(min(waits, default=0.0), 1),
                "daily_resets_at": next_quota_reset(),
                "configured_keys": len(self.credentials),
                "keys": [{"alias": c.alias, "project_group": c.project, "healthy": not c.invalid,
                          "successes": c.successes, "failures": c.failures, "last_error": c.last_error}
                         for c in self.credentials],
                "projects": [{"project_group": b.name,
                              "cooldown_seconds": round(max(0.0, b.cooldown_until - now), 1),
                              "requests_today": b.day_count if b.day == today else 0,
                              "daily_exhausted": b.day_exhausted and b.day == today,
                              "daily_budget": self.daily_budget}
                             for b in self.buckets.values()],
            }

    def any_available(self) -> bool:
        with self._lock:
            now = self._clock()
            return any(not c.invalid and self._bucket_block(self.buckets[c.project], now) is None
                       for c in self.credentials)
