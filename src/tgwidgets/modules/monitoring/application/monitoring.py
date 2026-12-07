"""Start error reporting and the heartbeat from the environment; each part is off when unset."""

from __future__ import annotations

import threading
from collections.abc import Callable, Mapping

from tgwidgets.modules.monitoring.infrastructure import errors
from tgwidgets.modules.monitoring.infrastructure.heartbeat import Heartbeat, check_url, send


def start(
    env: Mapping[str, str],
    last_ok: Callable[[], float],
    clock: Callable[[], float],
    send_ping: Callable[[str], None] = send,
) -> Callable[[], None]:
    """Return a stop function. Nothing runs when SENTRY_DSN and HC_PING_KEY are both unset."""
    errors.init(env.get("SENTRY_DSN") or None)
    key = env.get("HC_PING_KEY")
    stop = threading.Event()
    if key:
        Heartbeat(check_url(key), last_ok, clock, send_ping).start(stop)
    return stop.set
