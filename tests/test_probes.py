"""Probe server: /health, /ready (store and a recent getUpdates; no Telegram call), /metrics."""

import json
import urllib.error
import urllib.request
from collections.abc import Iterator
from typing import Any

import pytest

from tgwidgets.modules.monitoring.infrastructure import probes


def _get(port: int, path: str) -> tuple[int, bytes]:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=5) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


@pytest.fixture
def server() -> Iterator[tuple[int, dict[str, Any]]]:
    state: dict[str, Any] = {"last_ok": 1_000.0, "store": True}
    srv = probes.serve(
        {},
        lambda: state["last_ok"],
        lambda: bool(state["store"]),
        clock=lambda: 1_000.0,
        port=0,
    )
    try:
        yield srv.server_address[1], state
    finally:
        srv.shutdown()
        srv.server_close()


def test_health_is_live(server: tuple[int, dict[str, Any]]) -> None:
    port, _ = server
    status, body = _get(port, "/health")
    assert status == 200
    assert json.loads(body) == {"status": "ok"}


def test_ready_is_200_with_a_recent_poll_and_a_readable_store(
    server: tuple[int, dict[str, Any]],
) -> None:
    port, _ = server
    status, body = _get(port, "/ready")
    assert status == 200
    assert json.loads(body)["status"] == "ready"


def test_ready_is_503_when_the_last_poll_is_stale(server: tuple[int, dict[str, Any]]) -> None:
    port, state = server
    state["last_ok"] = 1_000.0 - probes.READY_WINDOW_S - 1
    status, _ = _get(port, "/ready")
    assert status == 503


def test_ready_is_503_when_the_store_is_unreadable(server: tuple[int, dict[str, Any]]) -> None:
    port, state = server
    state["store"] = False
    status, body = _get(port, "/ready")
    assert status == 503
    assert json.loads(body)["store"] is False


def test_metrics_are_exposed_without_ids(server: tuple[int, dict[str, Any]]) -> None:
    port, _ = server
    status, body = _get(port, "/metrics")
    text = body.decode()
    assert status == 200
    assert "tgwidgets_updates_total" in text
    assert "user_id" not in text and "chat_id" not in text


def test_unknown_path_is_404(server: tuple[int, dict[str, Any]]) -> None:
    port, _ = server
    assert _get(port, "/nope")[0] == 404


def test_port_defaults_and_reads_the_env() -> None:
    assert probes.port_from_env({}) == probes.DEFAULT_PORT
    assert probes.port_from_env({"TGWIDGETS_HEALTH_PORT": "9001"}) == 9001
