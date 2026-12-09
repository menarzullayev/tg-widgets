"""Healthchecks.io heartbeat (0008.11c): ping while healthy, /fail when Telegram has been silent.

Off unless HC_PING_KEY is set. The ping key never leaves this module's URL.
"""

from __future__ import annotations

import logging
import threading
import urllib.request
from collections.abc import Callable

log = logging.getLogger(__name__)

SLUG = "tg-widgets-bot"
INTERVAL = 60.0  # seconds between pings
MAX_SILENCE = 300.0  # last good Telegram call older than this means unhealthy


def check_url(key: str) -> str:
    return f"https://hc-ping.com/{key}/{SLUG}"


def ping_url(base: str, suffix: str) -> str:
    # ?create=1 comes last: /start and /fail are path suffixes, the query belongs to the whole URL.
    return f"{base}{suffix}?create=1"


def is_healthy(last_telegram_ok: float, now: float) -> bool:
    return now - last_telegram_ok < MAX_SILENCE


def send(url: str, timeout: float = 10.0) -> None:
    try:
        with urllib.request.urlopen(url, timeout=timeout):  # noqa: S310 - fixed Healthchecks URL
            pass
    except OSError as e:
        log.warning("heartbeat ping failed: %s", type(e).__name__)


class Heartbeat:
    def __init__(
        self,
        url: str | None,
        last_ok: Callable[[], float],
        clock: Callable[[], float],
        send_ping: Callable[[str], None] = send,
    ) -> None:
        self.url = url
        self.last_ok = last_ok
        self.clock = clock
        self.send_ping = send_ping

    def tick(self) -> str:
        """Send one ping and return its suffix: "" when healthy, "/fail" when not."""
        suffix = "" if is_healthy(self.last_ok(), self.clock()) else "/fail"
        if self.url:  # no key: the loop evaluates readiness and sends nothing
            self.send_ping(ping_url(self.url, suffix))
        return suffix

    def start(self, stop: threading.Event) -> threading.Thread:
        if self.url:
            self.send_ping(ping_url(self.url, "/start"))

        def loop() -> None:
            while not stop.wait(INTERVAL):
                self.tick()

        thread = threading.Thread(target=loop, name="heartbeat", daemon=True)
        thread.start()
        return thread
