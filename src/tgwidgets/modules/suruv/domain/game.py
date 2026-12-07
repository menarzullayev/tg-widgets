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

import json
import logging
import random
import re
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from typing import Any

from tgwidgets.i18n import DEFAULT, t
from tgwidgets.modules.widget.domain.widget import MAX_DATA_BYTES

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
HACKER = t("suruv-hacker")
TITLES = [
    (10000, "suruv-title-master"),
    (2000, "suruv-title-experienced"),
    (500, "suruv-title-shepherd"),
    (0, "suruv-title-kid"),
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
    def hand_in(
        self, uid: int, name: str, feed: int, defence: int, now: float, lang: str = DEFAULT
    ) -> dict[str, Any]:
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

        parts = [t("suruv-feed", lang, feed=str(accepted))] if accepted else []
        if counted_def:
            parts.append(t("suruv-defence", lang, defence=str(counted_def)))
        if born:
            numbers = ", ".join(f"#{n}" for n in born)
            parts.append(t("suruv-born", lang, numbers=numbers))
        msg = (
            t("suruv-thanks-with", lang, parts=" · ".join(parts))
            if parts
            else t("suruv-thanks", lang)
        )
        if hacker:
            msg = t(
                "suruv-over-limit", lang, accepted=str(accepted), hacker=t("suruv-hacker", lang)
            )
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

    def title(self, uid: str, lang: str = DEFAULT) -> str:
        u = self.d["users"][uid]
        if u["hk"]:
            return t("suruv-hacker", lang)
        if self.ranking()[0][0] == uid and u["g"] > 0:
            return t("suruv-title-top", lang)
        return t(next(key for limit, key in TITLES if u["g"] >= limit), lang)

    def chat(self, uid: int) -> str | None:
        u = self.d["users"].get(str(uid))
        if not u:
            return None
        return _dump(
            {"g": u["g"], "st": u["st"], "lm": u["lm"], "df": u["df"], "t": self.title(str(uid))}
        )
