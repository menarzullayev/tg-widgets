"""RSVP widget bot.

One shared widget (one object on Telegram's server) is shown to every user:
- public_data {"n": <people going>} is the same everywhere and updates live;
- chat_data {"me": true|false} is per message, i.e. this user's own answer.

The widget asks with request("go:1") / request("go:0"); the bot edits both
states and answers. Per the widget docs, a user's answer is committed to our
store only after the edit went through.
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

from tgwidgets.i18n import t
from tgwidgets.modules.state.infrastructure.store import Store
from tgwidgets.modules.telegram.infrastructure.api import ApiError, BotApi
from tgwidgets.modules.widget.domain.widget import check_data, load

log = logging.getLogger(__name__)

CAPTION = t("dacha-caption")
SHARED_EDIT_INTERVAL = 1.0  # a shared widget takes at most one edit per second


def _json(obj: object) -> str:
    return check_data(json.dumps(obj, separators=(",", ":")))


class WidgetBot:
    def __init__(
        self,
        api: BotApi,
        store: Store,
        widget_path: str | Path,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], object] = time.sleep,
    ):
        self.api = api
        self.store = store
        self.widget_path = Path(widget_path)
        self._clock = clock
        self._sleep = sleep
        self._last_shared_edit = float("-inf")

    # -- state -------------------------------------------------------------
    @property
    def rsvp(self) -> dict[str, bool]:
        return cast("dict[str, bool]", self.store.data.setdefault("rsvp", {}))

    def going(self, rsvp: dict[str, bool] | None = None) -> int:
        return sum(1 for v in (rsvp if rsvp is not None else self.rsvp).values() if v)

    # -- updates -----------------------------------------------------------
    def handle(self, update: dict[str, Any]) -> None:
        if "message" in update:
            self.on_message(update["message"])
        elif "widget_query" in update:
            self.on_widget_query(update["widget_query"])
        elif "shared_widget_query" in update:
            self.on_widget_query(update["shared_widget_query"])

    def on_message(self, msg: dict[str, Any]) -> None:
        text = (msg.get("text") or "").split()
        if text and text[0].split("@")[0] in ("/start", "/dacha"):
            self.send_dacha(msg["chat"]["id"], msg["from"]["id"])

    def send_dacha(self, chat_id: int, user_id: int) -> dict[str, Any]:
        html = load(self.widget_path)
        digest = hashlib.sha256(html.encode()).hexdigest()[:16]
        me = self.rsvp.get(str(user_id))
        chat_data = _json({"me": me}) if me is not None else None
        shared = self.store.data.get("shared")

        if shared and shared.get("hash") == digest:
            return cast(
                dict[str, Any],
                self.api.call(
                    "sendSharedWidget",
                    chat_id=chat_id,
                    widget_id=shared["widget_id"],
                    chat_data=chat_data,
                    caption=CAPTION,
                ),
            )
        # First send, or the HTML changed: a shared widget's code is fixed,
        # so a new layout needs a new shared widget.
        msg: dict[str, Any] = self.api.call(
            "sendWidget",
            chat_id=chat_id,
            html=html,
            is_shared=True,
            allow_queries=True,
            public_data=_json({"n": self.going()}),
            chat_data=chat_data,
            caption=CAPTION,
        )
        self.store.data["shared"] = {"hash": digest, "widget_id": msg["widget"]["id"]}
        self.store.save()
        return msg

    def on_widget_query(self, q: dict[str, Any]) -> None:
        data = q.get("data", "")
        if data not in ("go:1", "go:0"):
            self._answer(q, None)
            return
        want = data == "go:1"
        uid = str(q["from"]["id"])
        try:
            if "chat" in q and "message_id" in q:
                self._edit(
                    chat_id=q["chat"]["id"],
                    message_id=q["message_id"],
                    chat_data=_json({"me": want}),
                )
            new_rsvp = {**self.rsvp, uid: want}
            widget_id = q.get("widget_id") or self.store.data.get("shared", {}).get("widget_id")
            if widget_id:
                self._edit_shared(widget_id, _json({"n": self.going(new_rsvp)}))
        except ApiError as e:
            log.warning("widget edit failed: %s", e)
            self._answer(q, "err")
            return
        self.store.data["rsvp"] = new_rsvp
        self.store.save()
        self._answer(q, "ok")

    # -- helpers -----------------------------------------------------------
    def _edit(self, **params: Any) -> None:
        try:
            self.api.call("editMessageWidgetData", **params)
        except ApiError as e:
            if not e.not_modified:
                raise

    def _edit_shared(self, widget_id: str, public_data: str) -> None:
        wait = self._last_shared_edit + SHARED_EDIT_INTERVAL - self._clock()
        if wait > 0:
            self._sleep(wait)
        try:
            self.api.call(
                "editSharedWidgetData", widget_id=widget_id, public_data=public_data, cache_time=5
            )
        except ApiError as e:
            if not e.not_modified:
                raise
        self._last_shared_edit = self._clock()

    def _answer(self, q: dict[str, Any], data: str | None) -> None:
        try:
            self.api.call("answerWidgetQuery", widget_query_id=q["id"], data=data)
        except ApiError as e:
            log.warning("answerWidgetQuery failed: %s", e)
