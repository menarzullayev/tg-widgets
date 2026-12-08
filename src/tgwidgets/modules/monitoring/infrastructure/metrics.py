"""Prometheus metrics: a fixed update-kind vocabulary only, no user or chat ids (0008.22)."""

from __future__ import annotations

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, generate_latest

UPDATES = Counter("tgwidgets_updates_total", "Updates received, by kind", ["kind"])
TELEGRAM_ERRORS = Counter("tgwidgets_telegram_errors_total", "Failed getUpdates calls")
LAST_OK = Gauge(
    "tgwidgets_last_telegram_ok_timestamp_seconds", "Unix time of the last successful getUpdates"
)


def render() -> tuple[bytes, str]:
    return generate_latest(), CONTENT_TYPE_LATEST
