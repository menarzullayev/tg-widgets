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
        before_send=scrub,
        # Handlers catch and log their errors: this is what sends them (level=None: no breadcrumbs).
        integrations=[LoggingIntegration(level=None, event_level=logging.ERROR)],
        # No frame variables, cookies, URL params, request bodies or queues (template guard).
        data_collection={
            "user_info": False,
            "stack_frame_variables": False,
            "http_bodies": [],
            "cookies": {"mode": "off"},
            "url_query_params": {"mode": "off"},
            "database_query_data": False,
            "queues": False,
        },
        max_breadcrumbs=0,
        auto_enabling_integrations=False,
        traces_sample_rate=0.0,
    )
    return True
