"""Sentry error reporting: only ERROR logs and exceptions, tokens and personal data removed.

Off unless SENTRY_DSN is set.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any, cast

import sentry_sdk
from sentry_sdk.integrations.logging import LoggingIntegration
from sentry_sdk.types import Event, Hint

TOKEN_RE = re.compile(r"\d{6,}:[A-Za-z0-9_-]{30,}")
PERSONAL_KEYS = ("user", "request", "breadcrumbs")


def scrub(event: Event, hint: Hint) -> Event | None:
    """Drop personal keys and replace bot tokens everywhere in the event."""
    data: dict[str, Any] = dict(event)
    for key in PERSONAL_KEYS:
        data.pop(key, None)
    cleaned = TOKEN_RE.sub("<redacted>", json.dumps(data, ensure_ascii=False, default=str))
    return cast(Event, json.loads(cleaned))


def init(dsn: str | None) -> bool:
    if not dsn:
        return False
    sentry_sdk.init(
        dsn=dsn,
        integrations=[LoggingIntegration(level=logging.INFO, event_level=logging.ERROR)],
        before_send=scrub,
        traces_sample_rate=0.0,
    )
    return True
