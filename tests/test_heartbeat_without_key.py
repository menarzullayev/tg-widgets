"""The heartbeat loop runs without HC_PING_KEY (0008.11c); the key only decides the pings."""

import threading

import pytest

from tgwidgets.modules.monitoring.application import monitoring
from tgwidgets.modules.monitoring.infrastructure import heartbeat


def test_without_a_key_the_loop_evaluates_and_sends_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(heartbeat, "INTERVAL", 0.001)
    sent: list[str] = []
    clocks: list[float] = []

    def clock() -> float:
        clocks.append(1.0)
        return 1.0

    stop = monitoring.start({}, lambda: 1.0, clock, send_ping=sent.append)
    threading.Event().wait(0.05)
    stop()

    assert len(clocks) >= 2
    assert sent == []
