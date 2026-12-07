import json
from pathlib import Path
from typing import Any, cast

import pytest

from tgwidgets.modules.state.infrastructure.store import Store
from tgwidgets.modules.suruv.application.bot import SuruvBot
from tgwidgets.modules.suruv.domain.game import (
    BASE_CAP,
    DAILY_CAP,
    DEFENCE_CAP,
    FEED_PER_SHEEP,
    HACKER,
    RATE_CAP,
    RETURN_AFTER,
    START_FLOCK,
    Game,
    _dump,
)
from tgwidgets.modules.telegram.infrastructure.api import ApiError
from tgwidgets.modules.widget.domain.widget import MAX_DATA_BYTES

WIDGET = Path(__file__).resolve().parent.parent / "widgets" / "suruv.html"
T0 = 1_794_200_000.0  # 2026-11-09, afternoon in Tashkent
DAY = 86400


def game(rng: Any = lambda: 0.9) -> Any:
    return Game({}, rng=rng)


# -- caps and the hacker title ---------------------------------------------


def test_first_hand_in_within_cap_is_accepted() -> None:
    g = game()
    r = g.hand_in(1, "Ann", 500, 0, T0)
    assert r["accepted"] == 500 and not r["hacker"]
    u = g.d["users"]["1"]
    assert u["g"] == 500 and u["st"] == 1 and g.d["today"] == ["1"]


def test_over_the_time_cap_is_clipped_and_earns_hacker_title() -> None:
    g = game()
    g.hand_in(1, "Ann", 10, 0, T0)
    r = g.hand_in(1, "Ann", 5000, 0, T0 + 10)
    assert r["accepted"] == BASE_CAP + RATE_CAP * 10
    assert r["hacker"] and g.title("1") == HACKER


def test_daily_cap_holds_across_hand_ins() -> None:
    g = game()
    total = 0
    for i in range(10):  # two hours apart, each within the time cap
        total += g.hand_in(1, "Ann", 4000, 0, T0 + i * 7200)["accepted"] if i < 5 else 0
    r = g.hand_in(1, "Ann", 4000, 0, T0 + 5 * 7200)
    assert total == DAILY_CAP and r["accepted"] == 0 and r["hacker"]


def test_defence_over_cap_is_hacking_and_counts_only_during_events() -> None:
    g = game()
    assert g.hand_in(1, "Ann", 0, 5, T0)["msg"].count("🛡") == 0
    assert g.d["users"]["1"]["df"] == 0
    g.start_event(T0)
    ok = g.hand_in(2, "Bob", 0, 4, T0 + 1)
    assert ok["msg"] == "Rahmat! 🛡 4"  # no "+0 🌿" when only defence is handed in
    r = g.hand_in(1, "Ann", 0, DEFENCE_CAP + 1, T0 + 1)
    assert r["hacker"] and g.d["users"]["1"]["df"] == DEFENCE_CAP


# -- flock -------------------------------------------------------------------


def test_enough_feed_brings_a_numbered_lamb() -> None:
    g = game()
    need = FEED_PER_SHEEP * START_FLOCK
    r = g.hand_in(1, "Ann", need, 0, T0)
    assert r["born"] == [1] and g.d["flock"] == START_FLOCK + 1
    assert g.d["users"]["1"]["lm"] == 1 and "qo'zi #1" in r["msg"]


def test_hunger_eats_the_pool_over_time() -> None:
    g = game()
    g.hand_in(1, "Ann", 300, 0, T0)
    g.tick(T0 + 3600)
    assert g.d["pool"] == pytest.approx(300 - 0.02 * FEED_PER_SHEEP * START_FLOCK)


def test_streak_grows_on_consecutive_days_and_resets_after_a_gap() -> None:
    g = game()
    g.hand_in(1, "Ann", 1, 0, T0)
    g.hand_in(1, "Ann", 1, 0, T0 + DAY)
    assert g.d["users"]["1"]["st"] == 2
    g.hand_in(1, "Ann", 1, 0, T0 + 3 * DAY)
    assert g.d["users"]["1"]["st"] == 1


# -- events --------------------------------------------------------------------


def test_failed_defence_loses_sheep_that_come_back_later() -> None:
    g = game(rng=lambda: 0.1)  # < 0.5: two sheep run off
    g.start_event(T0)
    g.tick(T0 + 601)
    assert g.d["flock"] == START_FLOCK - 2 and g.d["event"] is None
    g.tick(T0 + 601 + RETURN_AFTER)
    assert g.d["flock"] == START_FLOCK


def test_successful_defence_loses_nothing() -> None:
    g = game()
    g.start_event(T0)
    need = g.d["event"]["need"]
    for uid in range(need):
        g.hand_in(uid, f"U{uid}", 0, 3, T0 + 1)
    g.tick(T0 + 601)
    assert g.d["flock"] == START_FLOCK


# -- views ---------------------------------------------------------------------


def test_public_state_fits_1024_bytes_with_long_names() -> None:
    g = game()
    long_name = "Ж" * 64 + " " + "Ж" * 64  # Telegram's longest first + last name, 2-byte letters
    for uid in range(8):
        g.hand_in(uid, long_name, 100 + uid, 0, T0)
    unguarded = {"top": [[long_name, 1, ""]] * 5}
    assert len(_dump(unguarded).encode()) > MAX_DATA_BYTES  # the guard is needed
    state = g.public(T0)
    assert len(state.encode()) <= MAX_DATA_BYTES
    assert len(json.loads(state)["top"]) >= 1


def test_public_state_shows_only_an_active_event() -> None:
    g = game()
    g.start_event(T0)
    assert json.loads(g.public(T0 + 1))["e"]["n"] >= 2
    assert json.loads(g.public(T0 + 601))["e"] is None


# -- bot glue --------------------------------------------------------------------


class FakeApi:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.fail: dict[str, ApiError] = {}

    def call(self, method: str, **p: Any) -> Any:
        self.calls.append((method, p))
        if method in self.fail:
            raise self.fail[method]
        if method == "sendWidget":
            return {"message_id": 1, "widget": {"id": "S1"}}
        return True

    def last(self, method: str) -> Any:
        return [p for m, p in self.calls if m == method][-1]

    def methods(self) -> list[str]:
        return [m for m, _ in self.calls]


class Clock:
    def __init__(self) -> None:
        self.t = T0

    def __call__(self) -> float:
        return self.t

    def sleep(self, s: float) -> None:
        self.t += s


@pytest.fixture
def bot(tmp_path: Path) -> Any:
    api, clock = FakeApi(), Clock()
    b = SuruvBot(
        cast(Any, api),
        Store(tmp_path / "s.json"),
        WIDGET,
        owner_id=42,
        clock=clock,
        sleep=clock.sleep,
        rng=lambda: 0.9,
    )
    return b, api, clock


def q(data: Any, uid: int = 7) -> dict[str, Any]:
    return {
        "widget_query": {
            "id": "q",
            "from": {"id": uid, "first_name": "Ann"},
            "chat": {"id": uid},
            "message_id": 9,
            "data": data,
            "chat_instance": "1",
        }
    }


def answer(api: Any) -> Any:
    return json.loads(api.last("answerWidgetQuery")["data"])


def test_start_creates_one_shared_widget(bot: Any) -> None:
    b, api, _ = bot
    b.handle({"message": {"chat": {"id": 1}, "from": {"id": 1}, "text": "/start"}})
    b.handle({"message": {"chat": {"id": 2}, "from": {"id": 2}, "text": "/start"}})
    assert api.methods() == ["sendWidget", "sendSharedWidget"]
    assert api.calls[0][1]["allow_queries"] and api.calls[0][1]["is_shared"]


def test_hand_in_edits_chat_state_answers_and_marks_shared_dirty(bot: Any) -> None:
    b, api, _ = bot
    b.handle({"message": {"chat": {"id": 1}, "from": {"id": 1}, "text": "/start"}})
    b.handle(q("g:120:0"))
    assert json.loads(api.last("editMessageWidgetData")["chat_data"])["g"] == 120
    assert answer(api)["ok"] == 1 and b.dirty
    b.flush()
    assert json.loads(api.last("editSharedWidgetData")["public_data"])["top"][0][1] == 120
    assert not b.dirty


@pytest.mark.parametrize("data", ["g:1", "g:-5:0", "g:1:2:3", "x:1:1", "g:99999999:0", ""])
def test_malformed_request_changes_nothing(bot: Any, data: Any) -> None:
    b, api, _ = bot
    b.handle(q(data))
    assert answer(api) == {"ok": 0}
    assert not b.store.data.get("users")


def test_failed_chat_edit_commits_nothing(bot: Any) -> None:
    b, api, _ = bot
    api.fail["editMessageWidgetData"] = ApiError(
        "editMessageWidgetData", 400, "Bad Request: message to edit not found"
    )
    b.handle(q("g:50:0"))
    assert answer(api) == {"ok": 0}
    assert not b.store.data.get("users") and not b.dirty


def test_failed_shared_edit_stays_dirty_for_retry(bot: Any) -> None:
    b, api, _ = bot
    b.handle({"message": {"chat": {"id": 1}, "from": {"id": 1}, "text": "/start"}})
    b.handle(q("g:50:0"))
    api.fail["editSharedWidgetData"] = ApiError(
        "editSharedWidgetData", 429, "Too Many Requests: retry after 1"
    )
    b.flush()
    assert b.dirty


def test_wolf_command_is_owner_only(bot: Any) -> None:
    b, api, _ = bot
    b.handle({"message": {"chat": {"id": 5}, "from": {"id": 5}, "text": "/bori"}})
    assert b.store.data.get("event") is None
    b.handle({"message": {"chat": {"id": 42}, "from": {"id": 42}, "text": "/bori"}})
    assert b.store.data["event"]["until"] > T0


def test_event_line_does_not_reuse_the_wolf_class() -> None:
    # Regression: #ev got class "w", the absolutely positioned wolf class,
    # and the event text was drawn over the flock numbers in Telegram.
    html = WIDGET.read_text("utf-8")
    assert ".w{" in html and 'className=ev()?"a"' in html
    assert "#ev.w" not in html and 'ev()?"w"' not in html
