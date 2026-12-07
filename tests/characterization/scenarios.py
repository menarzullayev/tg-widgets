"""Characterization scenarios: what the widgets do, recorded before and after the L3 move.

Every outside call (Telegram Bot API, clock, dice) is replaced by a fake that records its
input. The result is compared with golden.json, so any change in behaviour shows up as a diff.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from tgwidgets.modules.dacha.application.bot import WidgetBot
from tgwidgets.modules.state.infrastructure.store import Store
from tgwidgets.modules.suruv.application.bot import SuruvBot
from tgwidgets.modules.telegram.infrastructure.api import ApiError, BotApi
from tgwidgets.modules.widget.domain.widget import check_html

ROOT = Path(__file__).resolve().parents[2]
CHAT = 100
T0 = 1_750_000_000.0


class FakeApi(BotApi):
    """Records each call; returns the shape the bot expects; can fail one method once."""

    def __init__(
        self, fail: dict[str, ApiError] | None = None
    ) -> None:  # no network: BotApi unused
        self.calls: list[dict[str, Any]] = []
        self.fail: dict[str, ApiError] = dict(fail or {})

    def call(self, method: str, **params: Any) -> Any:
        self.calls.append({"method": method, "params": _redact(params)})
        if method in self.fail:
            raise self.fail.pop(method)
        if method in ("sendWidget", "sendSharedWidget"):
            return {"message_id": len(self.calls), "widget": {"id": f"w{len(self.calls)}"}}
        return True


class Clock:
    def __init__(self) -> None:
        self.now = T0
        self.slept: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, s: float) -> None:
        self.slept.append(s)
        self.now += s


def _redact(params: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in sorted(params.items()):
        if k == "html":
            out[k] = {"len": len(v), "sha256": hashlib.sha256(v.encode()).hexdigest()[:16]}
        else:
            out[k] = v
    return out


def _msg(uid: int, text: str) -> dict[str, Any]:
    return {"chat": {"id": CHAT}, "from": {"id": uid, "first_name": f"u{uid}"}, "text": text}


def _query(data: str, uid: int, qid: str) -> dict[str, Any]:
    return {"id": qid, "from": {"id": uid}, "data": data, "chat_instance": "ci"}


def widget_sizes() -> dict[str, list[int]]:
    sizes: dict[str, list[int]] = {}
    for path in sorted((ROOT / "widgets").rglob("*.html")):
        # Raw size only: the zlib size differs by a few bytes between platforms; the 4 KB limit
        # is enforced by tests/test_widget.py, not by this record.
        raw, _packed = check_html(path.read_text("utf-8"))
        sizes[str(path.relative_to(ROOT)).replace("\\", "/")] = [raw]
    return sizes


def dacha_session(tmp: Path) -> list[dict[str, Any]]:
    api, clock = FakeApi(), Clock()
    bot = WidgetBot(
        api, Store(tmp / "d.json"), ROOT / "widgets" / "dacha.html", clock=clock, sleep=clock.sleep
    )
    steps: list[dict[str, Any]] = []
    bot.handle({"message": _msg(1, "/start")})
    bot.handle({"message": _msg(2, "/dacha")})
    bot.handle({"widget_query": _query("go:1", 1, "a")})
    clock.now += 2
    bot.handle({"widget_query": _query("go:0", 2, "b")})
    bot.handle({"shared_widget_query": _query("go:1", 3, "c")})
    bot.handle({"widget_query": _query("bogus", 4, "d")})
    steps.append({"calls": api.calls})
    return steps


def suruv_session(tmp: Path) -> dict[str, Any]:
    api, clock = FakeApi(), Clock()
    bot = SuruvBot(
        api,
        Store(tmp / "s.json"),
        ROOT / "widgets" / "suruv.html",
        owner_id=42,
        clock=clock,
        sleep=clock.sleep,
        rng=lambda: 0.9,
    )
    bot.handle({"message": _msg(1, "/start")})
    bot.handle({"widget_query": _query("g:120:0", 1, "a")})
    bot.handle({"widget_query": _query("g:5000:0", 1, "b")})
    clock.now += 3600
    bot.handle({"widget_query": _query("g:40:0", 2, "c")})
    bot.handle({"widget_query": _query("g:0:900", 2, "d")})
    bot.handle({"message": _msg(42, "/bori")})
    bot.handle({"message": _msg(3, "/bori")})
    bot.tick()
    bot.flush()
    return {"calls": api.calls, "sleeps": clock.slept, "state": bot.store.data}


def capture(tmp: Path) -> dict[str, Any]:
    return {
        "widget_sizes": widget_sizes(),
        "dacha": dacha_session(tmp / "dacha"),
        "suruv": suruv_session(tmp / "suruv"),
    }
