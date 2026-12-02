from __future__ import annotations

import collections
import datetime
import json
import logging
from typing import Any, Dict, List
from opentelemetry import trace

from backend.app.security.sanitizer import OutputSanitizer

tracer = trace.get_tracer("nexus.orchestrator")


class StructuredLogger:
    """Structured JSON logger with correlation IDs and automatic PII/secret redaction."""

    def __init__(self, name: str = "nexus") -> None:
        self._logger = logging.getLogger(name)
        if not self._logger.handlers:
            handler = logging.StreamHandler()
            self._logger.addHandler(handler)
            self._logger.setLevel(logging.INFO)

    def log(self, level: str, event: str, correlation_id: str = "-", **fields: Any) -> None:
        safe_fields = OutputSanitizer.redact_sensitive_data(fields)
        record = {
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "level": level.upper(),
            "event": event,
            "correlation_id": correlation_id,
            **safe_fields,
        }
        line = json.dumps(record, default=str)
        getattr(self._logger, level.lower(), self._logger.info)(line)


class MetricsRegistry:
    """Prometheus-compatible metrics registry for counters, gauges, and latency histograms."""

    def __init__(self) -> None:
        self.counters: Dict[str, float] = collections.defaultdict(float)
        self.gauges: Dict[str, float] = collections.defaultdict(float)
        self.histograms: Dict[str, List[float]] = collections.defaultdict(list)

    def inc(self, name: str, value: float = 1.0, labels: Dict[str, str] | None = None) -> None:
        key = self._format_key(name, labels)
        self.counters[key] += value

    def set_gauge(self, name: str, value: float, labels: Dict[str, str] | None = None) -> None:
        key = self._format_key(name, labels)
        self.gauges[key] = value

    def observe(self, name: str, value: float, labels: Dict[str, str] | None = None) -> None:
        key = self._format_key(name, labels)
        self.histograms[key].append(value)
        if len(self.histograms[key]) > 1000:
            self.histograms[key] = self.histograms[key][-1000:]

    @staticmethod
    def _format_key(name: str, labels: Dict[str, str] | None) -> str:
        if not labels:
            return name
        lbl = ",".join(f'{k}="{v}"' for k, v in sorted(labels.items()))
        return f"{name}{{{lbl}}}"

    def render_prometheus(self) -> str:
        lines: List[str] = []
        for k, v in sorted(self.counters.items()):
            lines.append(f"{k} {v}")
        for k, v in sorted(self.gauges.items()):
            lines.append(f"{k} {v}")
        for k, vals in sorted(self.histograms.items()):
            if vals:
                avg = sum(vals) / len(vals)
                lines.append(f"{k}_count {len(vals)}")
                lines.append(f"{k}_avg {avg:.4f}")
        return "\n".join(lines) + "\n"


class CostAccountingService:
    """Tracks token usage and USD cost per workflow run, per tool, and per user."""

    def __init__(self) -> None:
        self.by_run: Dict[str, Dict[str, float]] = collections.defaultdict(
            lambda: {"prompt_tokens": 0.0, "completion_tokens": 0.0, "cost_usd": 0.0}
        )
        self.by_tool: Dict[str, float] = collections.defaultdict(float)
        self.by_user: Dict[str, float] = collections.defaultdict(float)

    def record(
        self,
        run_id: str,
        user_id: str,
        tool_id: str = "",
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        cost_usd: float = 0.0,
    ) -> None:
        self.by_run[run_id]["prompt_tokens"] += prompt_tokens
        self.by_run[run_id]["completion_tokens"] += completion_tokens
        self.by_run[run_id]["cost_usd"] += cost_usd
        if tool_id:
            self.by_tool[tool_id] += cost_usd
        if user_id:
            self.by_user[user_id] += cost_usd

    def summary(self) -> Dict[str, Any]:
        return {
            "total_cost_usd": round(sum(v["cost_usd"] for v in self.by_run.values()), 6),
            "by_run": dict(self.by_run),
            "by_tool": dict(self.by_tool),
            "by_user": dict(self.by_user),
        }
