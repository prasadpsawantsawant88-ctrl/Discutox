"""Per-model circuit breaker and local request pacing."""
from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any

from ..core.config import models_config


@dataclass
class HealthState:
    status: str = "healthy"          # healthy | cooldown | unavailable
    consecutive_failures: int = 0
    cooldown_until: float = 0.0
    last_error: str | None = None
    last_error_kind: str | None = None
    successes: int = 0
    failures: int = 0
    latencies: deque = field(default_factory=lambda: deque(maxlen=20))
    recent_calls: deque = field(default_factory=lambda: deque(maxlen=60))

    def to_dict(self, now: float) -> dict[str, Any]:
        total = self.successes + self.failures
        status = self.status
        if status == "cooldown" and now >= self.cooldown_until:
            status = "healthy"
        return {
            "status": status,
            "cooldown_remaining_s": max(0, round(self.cooldown_until - now)) if status == "cooldown" else 0,
            "consecutive_failures": self.consecutive_failures,
            "last_error_kind": self.last_error_kind,
            "last_error": self.last_error,
            "success_rate": round(self.successes / total, 3) if total else None,
            "avg_latency_ms": round(sum(self.latencies) / len(self.latencies)) if self.latencies else None,
            "calls": total,
        }


class ModelHealth:
    def __init__(self, cfg: dict[str, Any] | None = None, clock=time.time):
        cfg = (cfg or models_config()).get("health", {})
        self.threshold = int(cfg.get("failure_threshold", 3))
        self.cooldowns: dict[str, float] = {k: float(v) for k, v in cfg.get("cooldown_seconds", {}).items()}
        self.clock = clock
        self.states: dict[str, HealthState] = {}

    def _s(self, model: str) -> HealthState:
        return self.states.setdefault(model, HealthState())

    def is_available(self, model: str) -> bool:
        s = self._s(model)
        if s.status == "unavailable":
            return False
        if s.status == "cooldown":
            if self.clock() >= s.cooldown_until:
                s.status = "healthy"            # half-open: allow a probe request
                s.consecutive_failures = max(0, self.threshold - 1)
                return True
            return False
        return True

    def cooldown_remaining(self, model: str) -> float:
        s = self._s(model)
        return max(0.0, s.cooldown_until - self.clock()) if s.status == "cooldown" else 0.0

    def rpm_wait(self, model: str, local_rpm: int) -> float:
        """Seconds to wait to stay under our local per-model RPM pacing."""
        s = self._s(model)
        now = self.clock()
        while s.recent_calls and now - s.recent_calls[0] > 60:
            s.recent_calls.popleft()
        if local_rpm and len(s.recent_calls) >= local_rpm:
            return max(0.0, 60 - (now - s.recent_calls[0]))
        return 0.0

    def note_call(self, model: str) -> None:
        self._s(model).recent_calls.append(self.clock())

    def record_success(self, model: str, latency_ms: float) -> None:
        s = self._s(model)
        s.status = "healthy"
        s.consecutive_failures = 0
        s.successes += 1
        s.latencies.append(latency_ms)

    def record_failure(self, model: str, kind: str, message: str = "", retry_after: float | None = None) -> None:
        s = self._s(model)
        s.failures += 1
        s.consecutive_failures += 1
        s.last_error_kind = kind
        s.last_error = message[:200]
        if kind == "unavailable":
            s.status = "unavailable"
            return
        immediate = kind in ("rate_limit", "overloaded", "billing")
        if immediate or s.consecutive_failures >= self.threshold:
            base = self.cooldowns.get(kind, 60.0) if kind != "billing" else 6 * 3600.0
            duration = max(base, retry_after or 0.0)
            s.status = "cooldown"
            s.cooldown_until = self.clock() + duration

    def snapshot(self) -> dict[str, dict[str, Any]]:
        now = self.clock()
        return {m: s.to_dict(now) for m, s in self.states.items()}
