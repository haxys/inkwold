"""Structured logs and metrics."""

from __future__ import annotations

import json
import logging
from collections import deque
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_STANDARD = set(vars(logging.LogRecord("", 0, "", 0, "", (), None))) | {"message", "asctime"}


class JsonFormatter(logging.Formatter):
    """One JSON object per line. ``extra=`` fields are kept as fields."""

    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, Any] = {
            "at": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname.lower(),
            "logger": record.name,
            "event": record.getMessage(),
        }
        entry |= {k: v for k, v in vars(record).items() if k not in _STANDARD}
        if record.exc_info:
            entry["error"] = self.formatException(record.exc_info)
        return json.dumps(entry, default=str, ensure_ascii=False)


class RecentProblems(logging.Handler):
    """Keeps the last warnings and errors for the in-game admin view."""

    def __init__(self, size: int = 50) -> None:
        super().__init__(logging.WARNING)
        self.records: deque[str] = deque(maxlen=size)
        self.errors = 0

    def emit(self, record: logging.LogRecord) -> None:
        if record.levelno >= logging.ERROR:
            self.errors += 1
        detail = getattr(record, "problem", "") or getattr(record, "part", "")
        at = datetime.fromtimestamp(record.created, UTC).strftime("%H:%M:%S")
        self.records.append(
            f"{at} {record.levelname.lower()} {record.getMessage()} {detail}".strip()
        )


def configure_logging(path: Path | None, level: str = "INFO") -> None:
    root = logging.getLogger()
    root.setLevel(level)
    for old in list(root.handlers):
        root.removeHandler(old)
    handler: logging.Handler
    if path:
        from logging.handlers import RotatingFileHandler

        path.parent.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(path, maxBytes=10_000_000, backupCount=5, encoding="utf-8")
    else:
        handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root.addHandler(handler)


BUCKETS = (0.001, 0.0025, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5)


class Histogram:
    """Counts by bucket for scraping, plus recent samples for exact percentiles."""

    def __init__(self) -> None:
        self.counts = [0] * (len(BUCKETS) + 1)
        self.total = 0.0
        self.recent: deque[float] = deque(maxlen=2_000)

    def observe(self, seconds: float) -> None:
        index = next((i for i, edge in enumerate(BUCKETS) if seconds <= edge), len(BUCKETS))
        self.counts[index] += 1
        self.total += seconds
        self.recent.append(seconds)

    def percentile(self, percent: float) -> float:
        return percentile(sorted(self.recent), percent)


def percentile(ordered: Sequence[float], percent: float) -> float:
    if not ordered:
        return 0.0
    return ordered[min(len(ordered) - 1, int(len(ordered) * percent / 100))]


class Metrics:
    def __init__(self) -> None:
        self.counters: dict[str, int] = {}
        self.gauges: dict[str, float] = {}
        self.histograms: dict[str, Histogram] = {}

    def count(self, name: str, by: int = 1) -> None:
        self.counters[name] = self.counters.get(name, 0) + by

    def gauge(self, name: str, value: float) -> None:
        self.gauges[name] = value

    def time(self, name: str, seconds: float) -> None:
        self.histograms.setdefault(name, Histogram()).observe(seconds)

    def histogram(self, name: str) -> Histogram:
        return self.histograms.setdefault(name, Histogram())

    def exposition(self) -> str:
        """Prometheus text format."""
        out: list[str] = []
        for name, count in sorted(self.counters.items()):
            out += [f"# TYPE inkwold_{name}_total counter", f"inkwold_{name}_total {count}"]
        for name, value in sorted(self.gauges.items()):
            out += [f"# TYPE inkwold_{name} gauge", f"inkwold_{name} {value:g}"]
        for name, histogram in sorted(self.histograms.items()):
            out.append(f"# TYPE inkwold_{name}_seconds histogram")
            running = 0
            for edge, bucket in zip((*BUCKETS, "+Inf"), histogram.counts, strict=True):
                running += bucket
                out.append(f'inkwold_{name}_seconds_bucket{{le="{edge}"}} {running}')
            out += [
                f"inkwold_{name}_seconds_sum {histogram.total:.6f}",
                f"inkwold_{name}_seconds_count {running}",
            ]
        return "\n".join(out) + "\n"
