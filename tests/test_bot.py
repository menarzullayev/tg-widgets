import json
from pathlib import Path

import pytest

from tgwidgets.api import ApiError
from tgwidgets.bot import WidgetBot
from tgwidgets.store import Store

WIDGET = Path(__file__).resolve().parent.parent / "widgets" / "dacha.html"


class FakeApi:
    def __init__(self):
        self.calls = []
        self.fail = {}  # method -> ApiError

    def call(self, method, **params):
        self.calls.append((method, params))
        if method in self.fail:
            raise self.fail[method]
        if method == "sendWidget":
            return {"message_id": 1, "widget": {"id": "W1", "html": params["html"]}}
        if method == "sendSharedWidget":
            return {"message_id": 2}
        return True

    def methods(self):
        return [m for m, _ in self.calls]

    def last(self, method):
        return [p for m, p in self.calls if m == method][-1]


class Clock:
    def __init__(self):
        self.t = 100.0
        self.slept = []

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.slept.append(s)
        self.t += s


@pytest.fixture
def env(tmp_path):
    api, clock = FakeApi(), Clock()
    store = Store(tmp_path / "state.json")
    return api, store, WidgetBot(api, store, WIDGET, clock=clock, sleep=clock.sleep), clock


def query(data, uid=7, qid="q1"):
    return {
        "widget_query": {
            "id": qid,
            "from": {"id": uid},
            "chat": {"id": uid},
            "message_id": 50,
            "widget_id": "W1",
            "data": data,
            "chat_instance": "1",
        }
    }


def start(uid):
    return {"message": {"chat": {"id": uid}, "from": {"id": uid}, "text": "/start"}}


def test_first_start_creates_a_shared_widget_then_reuses_it(env, tmp_path):
    api, store, bot, _ = env
    bot.handle(start(1))
    p = api.last("sendWidget")
    assert p["is_shared"] and p["allow_queries"]
    assert json.loads(p["public_data"]) == {"n": 0}
    assert p["chat_data"] is None
    bot.handle(start(2))
    assert api.methods() == ["sendWidget", "sendSharedWidget"]
    assert api.last("sendSharedWidget")["widget_id"] == "W1"
    assert json.loads((tmp_path / "state.json").read_text())["shared"]["widget_id"] == "W1"


def test_changed_html_creates_a_new_shared_widget(env):
    api, store, bot, _ = env
    bot.handle(start(1))
    store.data["shared"]["hash"] = "stale"
    bot.handle(start(2))
    assert api.methods() == ["sendWidget", "sendWidget"]


def test_vote_edits_both_states_commits_and_answers_ok(env):
    api, store, bot, _ = env
    bot.handle(query("go:1"))
    assert api.methods() == ["editMessageWidgetData", "editSharedWidgetData", "answerWidgetQuery"]
    assert json.loads(api.last("editMessageWidgetData")["chat_data"]) == {"me": True}
    assert json.loads(api.last("editSharedWidgetData")["public_data"]) == {"n": 1}
    assert api.last("answerWidgetQuery") == {"widget_query_id": "q1", "data": "ok"}
    assert store.data["rsvp"] == {"7": True}


def test_returning_user_gets_own_answer_as_chat_data(env):
    api, store, bot, _ = env
    bot.handle(start(1))
    bot.handle(query("go:0", uid=9))
    bot.handle(start(9))
    assert json.loads(api.last("sendSharedWidget")["chat_data"]) == {"me": False}


def test_failed_edit_does_not_commit_and_answers_err(env):
    api, store, bot, _ = env
    api.fail["editSharedWidgetData"] = ApiError("editSharedWidgetData", 429, "Too Many Requests")
    bot.handle(query("go:1"))
    assert "rsvp" not in store.data or store.data["rsvp"] == {}
    assert api.last("answerWidgetQuery")["data"] == "err"


def test_not_modified_counts_as_done(env):
    api, store, bot, _ = env
    api.fail["editMessageWidgetData"] = ApiError(
        "editMessageWidgetData", 400, "Bad Request: message is not modified"
    )
    bot.handle(query("go:1"))
    assert store.data["rsvp"] == {"7": True}
    assert api.last("answerWidgetQuery")["data"] == "ok"


def test_unknown_request_is_answered_without_state_change(env):
    api, store, bot, _ = env
    bot.handle(query("hack:1"))
    assert api.methods() == ["answerWidgetQuery"]
    assert api.last("answerWidgetQuery")["data"] is None
    assert not store.data.get("rsvp")


def test_shared_edits_are_spaced_one_second_apart(env):
    api, store, bot, clock = env
    bot.handle(query("go:1", uid=1, qid="a"))
    bot.handle(query("go:1", uid=2, qid="b"))
    assert clock.slept and abs(clock.slept[-1] - 1.0) < 1e-9
    assert json.loads(api.last("editSharedWidgetData")["public_data"]) == {"n": 2}
