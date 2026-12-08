"""HTTP probes on 127.0.0.1: /health (liveness), /ready (state store readable and the last
successful getUpdates under 5 minutes old), /metrics (0008.22).

The readiness value is recorded by the polling loop; /ready never calls Telegram.
"""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from tgwidgets.modules.monitoring.infrastructure import metrics

READY_WINDOW_S = 300.0
HOST = "127.0.0.1"
DEFAULT_PORT = 8082


def port_from_env(env: dict[str, str]) -> int:
    raw = env.get("TGWIDGETS_HEALTH_PORT", "").strip()
    return int(raw) if raw else DEFAULT_PORT


def _handler(
    last_ok: Callable[[], float], store_ok: Callable[[], bool], clock: Callable[[], float]
) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def _send(self, status: int, body: bytes, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            if self.path == "/health":
                self._send(200, b'{"status": "ok"}', "application/json")
            elif self.path == "/ready":
                db = bool(store_ok())
                age = clock() - last_ok()
                ready = db and age < READY_WINDOW_S
                body: dict[str, Any] = {
                    "status": "ready" if ready else "not_ready",
                    "store": db,
                    "telegram_ok_age_s": round(age, 1),
                }
                self._send(200 if ready else 503, json.dumps(body).encode(), "application/json")
            elif self.path == "/metrics":
                payload, content_type = metrics.render()
                self._send(200, payload, content_type.split(";")[0])
            else:
                self._send(404, b"", "text/plain")

        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            return None

    return Handler


def serve(
    env: dict[str, str],
    last_ok: Callable[[], float],
    store_ok: Callable[[], bool],
    clock: Callable[[], float] = time.time,
    port: int | None = None,
) -> ThreadingHTTPServer:
    """Start the probe server in a daemon thread; port 0 picks a free port (tests)."""
    server = ThreadingHTTPServer(
        (HOST, port_from_env(env) if port is None else port), _handler(last_ok, store_ok, clock)
    )
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server
