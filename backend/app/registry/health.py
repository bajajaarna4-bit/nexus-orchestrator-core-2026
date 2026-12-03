from __future__ import annotations

import collections
import datetime
import time
from typing import Any, Callable, Dict, List, Optional

from backend.app.domain.enums import CircuitBreakerState
from backend.app.domain.schemas import ToolHealthReport


def _percentile(sorted_vals: List[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    k = (len(sorted_vals) - 1) * (pct / 100.0)
    f = int(k)
    c = min(f + 1, len(sorted_vals) - 1)
    if f == c:
        return float(sorted_vals[f])
    return float(sorted_vals[f] + (sorted_vals[c] - sorted_vals[f]) * (k - f))


class CircuitBreaker:
    """Three-state Circuit Breaker (CLOSED -> OPEN -> HALF_OPEN -> CLOSED)."""

    def __init__(
        self,
        failure_threshold: int = 5,
        reset_timeout_seconds: float = 30.0,
        half_open_success_threshold: int = 2,
    ) -> None:
        self.failure_threshold = failure_threshold
        self.reset_timeout_seconds = reset_timeout_seconds
        self.half_open_success_threshold = half_open_success_threshold

        self.state: CircuitBreakerState = CircuitBreakerState.CLOSED
        self.consecutive_failures: int = 0
        self.consecutive_successes: int = 0
        self.last_state_change: float = time.monotonic()

    def can_execute(self) -> bool:
        now = time.monotonic()
        if self.state == CircuitBreakerState.CLOSED:
            return True
        elif self.state == CircuitBreakerState.OPEN:
            if now - self.last_state_change >= self.reset_timeout_seconds:
                self.state = CircuitBreakerState.HALF_OPEN
                self.consecutive_successes = 0
                self.last_state_change = now
                return True
            return False
        elif self.state == CircuitBreakerState.HALF_OPEN:
            return True
        return False

    def record_success(self) -> None:
        if self.state == CircuitBreakerState.HALF_OPEN:
            self.consecutive_successes += 1
            if self.consecutive_successes >= self.half_open_success_threshold:
                self.state = CircuitBreakerState.CLOSED
                self.consecutive_failures = 0
                self.last_state_change = time.monotonic()
        elif self.state == CircuitBreakerState.CLOSED:
            self.consecutive_failures = 0

    def record_failure(self) -> None:
        self.consecutive_failures += 1
        if self.state in (CircuitBreakerState.CLOSED, CircuitBreakerState.HALF_OPEN):
            if self.consecutive_failures >= self.failure_threshold or self.state == CircuitBreakerState.HALF_OPEN:
                self.state = CircuitBreakerState.OPEN
                self.last_state_change = time.monotonic()


class ToolHealthTracker:
    """Tracks rolling reliability, EMA latency, and percentile statistics for a tool version."""

    def __init__(
        self,
        tool_id: str,
        version: str,
        alpha: float = 0.2,
        window_size: int = 100,
        failure_threshold: int = 5,
        reset_timeout: float = 30.0,
    ) -> None:
        self.tool_id = tool_id
        self.version = version
        self.alpha = alpha
        self.circuit_breaker = CircuitBreaker(
            failure_threshold=failure_threshold,
            reset_timeout_seconds=reset_timeout,
        )

        self.success_rate_ema: float = 1.0
        self.latency_p50_ema: float = 100.0
        self.latency_p95_ema: float = 300.0
        self.recent_latencies: collections.deque[float] = collections.deque(maxlen=window_size)
        self.last_probe_time: Optional[datetime.datetime] = None
        self.total_calls: int = 0
        self.failed_calls: int = 0

    def record_outcome(self, success: bool, latency_ms: float) -> None:
        self.total_calls += 1
        self.recent_latencies.append(latency_ms)

        # Update success rate EMA
        score = 1.0 if success else 0.0
        self.success_rate_ema = (self.alpha * score) + ((1.0 - self.alpha) * self.success_rate_ema)

        # Update circuit breaker
        if success:
            self.circuit_breaker.record_success()
        else:
            self.failed_calls += 1
            self.circuit_breaker.record_failure()

        # Update rolling percentiles
        if len(self.recent_latencies) >= 5:
            sorted_latencies = sorted(self.recent_latencies)
            p50 = _percentile(sorted_latencies, 50.0)
            p95 = _percentile(sorted_latencies, 95.0)
            self.latency_p50_ema = (self.alpha * p50) + ((1.0 - self.alpha) * self.latency_p50_ema)
            self.latency_p95_ema = (self.alpha * p95) + ((1.0 - self.alpha) * self.latency_p95_ema)
        else:
            self.latency_p50_ema = latency_ms
            self.latency_p95_ema = latency_ms * 1.5

    def get_report(self) -> ToolHealthReport:
        return ToolHealthReport(
            tool_id=self.tool_id,
            version=self.version,
            circuit_breaker_state=self.circuit_breaker.state,
            consecutive_failures=self.circuit_breaker.consecutive_failures,
            success_rate_ema=round(self.success_rate_ema, 4),
            latency_p50_ema=round(self.latency_p50_ema, 2),
            latency_p95_ema=round(self.latency_p95_ema, 2),
            last_probe_time=self.last_probe_time,
            is_healthy=self.circuit_breaker.state == CircuitBreakerState.CLOSED and self.success_rate_ema >= 0.70,
        )


class HealthMonitorService:
    """Global registry of health trackers and active probe execution."""

    def __init__(self) -> None:
        self._trackers: Dict[str, ToolHealthTracker] = {}

    def get_or_create_tracker(self, tool_id: str, version: str) -> ToolHealthTracker:
        key = f"{tool_id}:{version}"
        if key not in self._trackers:
            self._trackers[key] = ToolHealthTracker(tool_id=tool_id, version=version)
        return self._trackers[key]

    def record_call(self, tool_id: str, version: str, success: bool, latency_ms: float) -> None:
        tracker = self.get_or_create_tracker(tool_id, version)
        tracker.record_outcome(success=success, latency_ms=latency_ms)

    def is_available(self, tool_id: str, version: str) -> bool:
        tracker = self.get_or_create_tracker(tool_id, version)
        return tracker.circuit_breaker.can_execute()

    def get_all_reports(self) -> List[ToolHealthReport]:
        return [tracker.get_report() for tracker in self._trackers.values()]
