"""Suruv.ai: one shared flock for the group. See docs/suruv-ai-spec.md.

Members collect feed inside the widget and hand it in with
TelegramWidget.request("g:<feed>:<defence>"). The bot caps each hand-in
against the time since the member's previous one and a daily limit; going
over the cap is allowed but earns the "Haker cho'pon" title (the owner's
"open hacker mode").

Shared state (public_data) is the flock, the active event and the top five;
chat state (chat_data) is the viewer's own numbers.
"""

from __future__ import annotations

import copy
import hashlib
import json
import logging
import random
import re
import time
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .api import ApiError, BotApi
from .store import Store
from .widget import MAX_DATA_BYTES, load

log = logging.getLogger(__name__)

TASHKENT = timezone(timedelta(hours=5))
START_FLOCK = 12
FEED_PER_SHEEP = 50  # a lamb needs FEED_PER_SHEEP * flock feed
HUNGER_PER_HOUR = 0.02  # share of a lamb's feed the flock eats per hour
BASE_CAP = 300  # feed allowed on top of the time-based cap
RATE_CAP = 60  # feed per second since the member's last hand-in
WINDOW = 2 * 3600  # longest gap the time-based cap counts
DAILY_CAP = 20000
DEFENCE_CAP = 60
EVENT_SECONDS = 600
EVENT_COOLDOWN = 3 * 3600
EVENT_CHANCE = 1 / 40  # per tick once the cooldown has passed
RETURN_AFTER = 24 * 3600  # sheep that ran off come back after this
HACKER = "Haker cho'pon 🕶️"
TITLES = [
    (10000, "Ustoz cho'pon"),
    (2000, "Tajribali cho'pon"),
    (500, "Cho'pon"),
    (0, "Cho'pon bola"),
]
REQUEST = re.compile(r"^g:(\d{1,7}):(\d{1,4})$")


def _day(now: float) -> str:
    return datetime.fromtimestamp(now, TASHKENT).strftime("%Y-%m-%d")


def _dump(obj: object) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


class Game:
    def __init__(self, data: dict[str, Any], rng: Callable[[], float] = random.random):
        self.d = data
        self.rng = rng
        for k, v in (
            ("flock", START_FLOCK),
            ("pool", 0.0),
            ("lambs", 0),
            ("users", {}),
            ("event", None),
            ("last_event", 0.0),
            ("runaway", []),
            ("day", ""),
            ("today", []),
            ("fed_at", None),
        ):
            data.setdefault(k, v)

    # -- flock -------------------------------------------------------------
    def need(self) -> int:
        return int(FEED_PER_SHEEP * self.d["flock"])

    def feed_pct(self) -> int:
        return min(100, int(self.d["pool"] * 100 / self.need()))

    def _hunger(self, now: float) -> None:
        d = self.d
        if d["fed_at"] is not None:
            eaten = (now - d["fed_at"]) / 3600 * HUNGER_PER_HOUR * self.need()
            d["pool"] = max(0.0, d["pool"] - eaten)
        d["fed_at"] = now

    def _roll_day(self, now: float) -> None:
        if self.d["day"] != _day(now):
            self.d["day"], self.d["today"] = _day(now), []

    def event_active(self, now: float) -> bool:
        e = self.d["event"]
        return bool(e) and e["until"] > now

    # -- actions -----------------------------------------------------------
    def hand_in(self, uid: int, name: str, feed: int, defence: int, now: float) -> dict[str, Any]:
        d = self.d
        self._hunger(now)
        self._roll_day(now)
        today = _day(now)
        u = d["users"].setdefault(
            str(uid),
            {
                "g": 0,
                "st": 0,
                "ld": "",
                "lm": 0,
                "df": 0,
                "hk": False,
                "last": None,
                "dd": "",
                "dt": 0,
            },
        )
        u["n"] = name
        elapsed = WINDOW if u["last"] is None else min(WINDOW, max(0.0, now - u["last"]))
        used_today = u["dt"] if u["dd"] == today else 0
        allowed = max(0, min(BASE_CAP + int(RATE_CAP * elapsed), DAILY_CAP - used_today))
        hacker = feed > allowed or defence > DEFENCE_CAP
        accepted = min(feed, allowed)
        counted_def = min(defence, DEFENCE_CAP) if self.event_active(now) else 0

        if hacker:
            u["hk"] = True
        if u["ld"] != today:
            yesterday = _day(now - 86400)
            u["st"] = u["st"] + 1 if u["ld"] == yesterday else 1
            u["ld"] = today
        u["g"] += accepted
        u["dd"], u["dt"] = today, used_today + accepted
        u["last"] = now
        if str(uid) not in d["today"]:
            d["today"].append(str(uid))

        born = []
        d["pool"] += accepted
        while d["pool"] >= self.need():
            d["pool"] -= self.need()
            d["flock"] += 1
            d["lambs"] += 1
            u["lm"] += 1
            born.append(d["lambs"])

        if counted_def:
            u["df"] += counted_def
            e = d["event"]
            if str(uid) not in e["who"]:
                e["who"].append(str(uid))

        parts = [f"+{accepted} 🌿"] if accepted else []
        if counted_def:
            parts.append(f"🛡 {counted_def}")
        if born:
            parts.append("🍼 qo'zi #" + ", #".join(map(str, born)) + " tug'ildi!")
        msg = "Rahmat! " + " · ".join(parts) if parts else "Rahmat!"
        if hacker:
            msg = f"Limitdan oshdingiz: {accepted} qabul qilindi. Endi siz {HACKER}"
        return {"accepted": accepted, "born": born, "hacker": hacker, "msg": msg}

    def start_event(self, now: float) -> None:
        week = now - 86400
        active = sum(1 for u in self.d["users"].values() if u["last"] and u["last"] > week)
        need = max(2, min(5, round(active * 0.3)))
        self.d["event"] = {"until": now + EVENT_SECONDS, "need": need, "who": []}
        self.d["last_event"] = now

    def tick(self, now: float) -> bool:
        """Time-driven changes: hunger, event end, returns, new events."""
        d = self.d
        before = (d["flock"], self.feed_pct(), bool(d["event"]))
        self._hunger(now)
        e = d["event"]
        if e and e["until"] <= now:
            if len(e["who"]) < e["need"]:
                lost = min(d["flock"] - 1, 1 + (self.rng() < 0.5))
                if lost > 0:
                    d["flock"] -= lost
                    d["runaway"].append([now + RETURN_AFTER, lost])
                log.info("wolf event lost %s sheep", lost)
            d["event"] = None
        back = [r for r in d["runaway"] if r[0] <= now]
        if back:
            d["flock"] += sum(r[1] for r in back)
            d["runaway"] = [r for r in d["runaway"] if r[0] > now]
        if not d["event"] and now - d["last_event"] > EVENT_COOLDOWN and self.rng() < EVENT_CHANCE:
            self.start_event(now)
        return before != (d["flock"], self.feed_pct(), bool(d["event"]))

    # -- views -------------------------------------------------------------
    def _leaders(self) -> dict[str, str]:
        users = self.d["users"]
        badges: dict[str, str] = {}
        for key, mark in (("st", "🔥"), ("df", "🛡"), ("lm", "🍼")):
            best = max(users.items(), key=lambda kv: kv[1][key], default=None)
            if best and best[1][key] > 0:
                badges[best[0]] = badges.get(best[0], "") + mark
        for uid, u in users.items():
            if u["hk"]:
                badges[uid] = badges.get(uid, "") + "🕶"
        return badges

    def ranking(self) -> list[tuple[str, dict[str, Any]]]:
        return sorted(self.d["users"].items(), key=lambda kv: -kv[1]["g"])

    def public(self, now: float) -> str:
        badges = self._leaders()
        top = [[u["n"], u["g"], badges.get(uid, "")] for uid, u in self.ranking()[:5]]
        e = self.d["event"] if self.event_active(now) else None
        state = {
            "s": self.d["flock"],
            "f": self.feed_pct(),
            "l": self.d["lambs"],
            "d": len(self.d["today"]),
            "e": {"u": int(e["until"]), "n": e["need"], "h": len(e["who"])} if e else None,
            "top": top,
        }
        # Names are user-controlled and the state has a hard 1024-byte limit:
        # shorten names, then drop rows, until it fits.
        for cut in (16, 10, 6):
            for row in top:
                row[0] = row[0][:cut]
            if len(_dump(state).encode()) <= MAX_DATA_BYTES:
                return _dump(state)
        while top and len(_dump(state).encode()) > MAX_DATA_BYTES:
            top.pop()
        return _dump(state)

    def title(self, uid: str) -> str:
        u = self.d["users"][uid]
        if u["hk"]:
            return HACKER
        if self.ranking()[0][0] == uid and u["g"] > 0:
            return "Bosh cho'pon 👑"
        return next(t for limit, t in TITLES if u["g"] >= limit)

    def chat(self, uid: int) -> str | None:
        u = self.d["users"].get(str(uid))
        if not u:
            return None
        return _dump(
            {"g": u["g"], "st": u["st"], "lm": u["lm"], "df": u["df"], "t": self.title(str(uid))}
        )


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
                text="🐺 Bo'ri hodisasi boshlandi (10 daqiqa).",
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
            user["id"], name.strip() or "Cho'pon", int(m[1]), int(m[2]), self.clock()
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
