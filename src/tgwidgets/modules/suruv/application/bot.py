"""Suruv.ai application layer: the Telegram handlers around the pure game."""

from __future__ import annotations

import copy
import hashlib
import logging
import random
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from tgwidgets.i18n import t
from tgwidgets.modules.state.infrastructure.store import Store
from tgwidgets.modules.suruv.domain.game import REQUEST, Game, _dump
from tgwidgets.modules.telegram.infrastructure.api import ApiError, BotApi
from tgwidgets.modules.widget.domain.widget import load

log = logging.getLogger(__name__)


class SuruvBot:
    def __init__(
        self,
        api: BotApi,
        store: Store,
        widget_path: str | Path,
        owner_id: int | None = None,
        clock: Callable[[], float] = time.time,
        sleep: Callable[[float], object] = time.sleep,
        rng: Callable[[], float] = random.random,
    ):
        self.api, self.store, self.widget_path = api, store, Path(widget_path)
        self.owner_id, self.clock, self.sleep, self.rng = owner_id, clock, sleep, rng
        self.game = Game(store.data, rng)
        self.dirty = False
        self._last_shared_edit = float("-inf")

    def handle(self, update: dict[str, Any]) -> None:
        if "message" in update:
            self.on_message(update["message"])
        elif "widget_query" in update:
            self.on_query(update["widget_query"])
        elif "shared_widget_query" in update:
            self.on_query(update["shared_widget_query"])

    def on_message(self, msg: dict[str, Any]) -> None:
        cmd = ((msg.get("text") or "").split() or [""])[0].split("@")[0]
        uid = msg["from"]["id"]
        if cmd in ("/start", "/suruv"):
            self.send(msg["chat"]["id"], uid)
        elif cmd == "/bori" and uid == self.owner_id:
            self.game.start_event(self.clock())
            self.dirty = True
            self.store.save()
            self.api.call(
                "sendMessage",
                chat_id=msg["chat"]["id"],
                text=t("suruv-wolf-started"),
            )

    def send(self, chat_id: int, uid: int) -> dict[str, Any]:
        html = load(self.widget_path)
        digest = hashlib.sha256(html.encode()).hexdigest()[:16]
        shared = self.store.data.get("shared")
        now = self.clock()
        if shared and shared.get("hash") == digest:
            msg: dict[str, Any] = self.api.call(
                "sendSharedWidget",
                chat_id=chat_id,
                widget_id=shared["widget_id"],
                chat_data=self.game.chat(uid),
            )
        else:
            msg = self.api.call(
                "sendWidget",
                chat_id=chat_id,
                html=html,
                is_shared=True,
                allow_queries=True,
                public_data=self.game.public(now),
                chat_data=self.game.chat(uid),
            )
            self.store.data["shared"] = {"hash": digest, "widget_id": msg["widget"]["id"]}
            self.store.save()
        return msg

    def on_query(self, q: dict[str, Any]) -> None:
        m = REQUEST.match(q.get("data", ""))
        if not m:
            return self._answer(q, {"ok": 0})
        user = q["from"]
        name = (user.get("first_name") or "") + (
            " " + user["last_name"] if user.get("last_name") else ""
        )
        # Work on a copy: the store only takes the result once the edit succeeded.
        trial = Game(copy.deepcopy(self.store.data), self.rng)
        res = trial.hand_in(
            user["id"],
            name.strip() or t("suruv-default-name"),
            int(m[1]),
            int(m[2]),
            self.clock(),
        )
        try:
            if "chat" in q and "message_id" in q:
                self._edit(
                    chat_id=q["chat"]["id"],
                    message_id=q["message_id"],
                    chat_data=trial.chat(user["id"]),
                )
        except ApiError as e:
            log.warning("chat_data edit failed: %s", e)
            return self._answer(q, {"ok": 0})
        self.store.data.clear()
        self.store.data.update(trial.d)
        self.game = Game(self.store.data, self.rng)
        self.store.save()
        self.dirty = True
        self._answer(q, {"ok": 1, "m": res["msg"]})

    def tick(self) -> None:
        if self.game.tick(self.clock()):
            self.dirty = True
            self.store.save()

    def flush(self) -> None:
        """Push the shared state; at most one edit per second, retried on failure."""
        shared = self.store.data.get("shared")
        if not self.dirty or not shared:
            return
        wait = self._last_shared_edit + 1.0 - self.clock()
        if wait > 0:
            self.sleep(wait)
        try:
            self.api.call(
                "editSharedWidgetData",
                widget_id=shared["widget_id"],
                public_data=self.game.public(self.clock()),
                cache_time=5,
            )
        except ApiError as e:
            if not e.not_modified:
                log.warning("shared edit failed, will retry: %s", e)
                return
        self.dirty = False
        self._last_shared_edit = self.clock()

    def _edit(self, **params: Any) -> None:
        try:
            self.api.call("editMessageWidgetData", **params)
        except ApiError as e:
            if not e.not_modified:
                raise

    def _answer(self, q: dict[str, Any], data: dict[str, Any]) -> None:
        try:
            self.api.call("answerWidgetQuery", widget_query_id=q["id"], data=_dump(data))
        except ApiError as e:
            log.warning("answerWidgetQuery failed: %s", e)
