"""Monitoring is off unless configured; pings and errors never carry tokens or personal data."""

import logging
import urllib.request
from typing import Any, cast

import pytest
import sentry_sdk
from sentry_sdk.types import Event

from tgwidgets.modules.monitoring.application import monitoring
from tgwidgets.modules.monitoring.infrastructure import errors, heartbeat

KEY = "abc123"
URL = f"https://hc-ping.com/{KEY}/tg-widgets-bot"


class Recorder:
    def __init__(self) -> None:
        self.urls: list[str] = []

    def __call__(self, url: str) -> None:
        self.urls.append(url)


def test_healthy_within_five_minutes_only() -> None:
    assert heartbeat.is_healthy(last_telegram_ok=1000.0, now=1299.0)
    assert not heartbeat.is_healthy(last_telegram_ok=1000.0, now=1300.0)


def test_tick_pings_plain_when_healthy_and_fail_when_silent() -> None:
    rec = Recorder()
    hb = heartbeat.Heartbeat(URL, last_ok=lambda: 1000.0, clock=lambda: 1100.0, send_ping=rec)
    assert hb.tick() == ""
    hb.clock = lambda: 2000.0
    assert hb.tick() == "/fail"
    assert rec.urls == [URL + "?create=1", URL + "/fail?create=1"]


def test_check_url_uses_slug_and_key_only() -> None:
    assert heartbeat.check_url(KEY) == URL


def test_every_ping_carries_create_last() -> None:
    for suffix in ("", "/start", "/fail"):
        url = heartbeat.ping_url(URL, suffix)
        assert url == f"{URL}{suffix}?create=1"
        assert url.count("?") == 1


def test_ping_failure_is_logged_not_raised(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def boom(*_: Any, **__: Any) -> None:
        raise OSError("no route")

    monkeypatch.setattr(urllib.request, "urlopen", boom)
    with caplog.at_level(logging.WARNING):
        heartbeat.send(URL)
    assert "heartbeat ping failed: OSError" in caplog.text
    assert KEY not in caplog.text


def test_start_is_off_without_any_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    sent: list[str] = []

    def fake_init(dsn: str | None) -> bool:
        sent.append(f"sentry:{dsn}")
        return False

    monkeypatch.setattr(errors, "init", fake_init)
    stop = monitoring.start({}, lambda: 0.0, lambda: 0.0, send_ping=sent.append)
    stop()
    assert sent == ["sentry:None"]


def test_start_pings_and_stops_with_the_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(errors, "init", lambda dsn: False)
    rec = Recorder()
    stop = monitoring.start({"HC_PING_KEY": KEY}, lambda: 0.0, lambda: 0.0, send_ping=rec)
    assert rec.urls[0] == URL + "/start?create=1"
    assert callable(stop)
    stop()


def test_sentry_is_off_without_dsn(monkeypatch: pytest.MonkeyPatch) -> None:
    called: list[str] = []
    monkeypatch.setattr(sentry_sdk, "init", lambda **kw: called.append("init"))
    assert errors.init(None) is False
    assert called == []


def test_sentry_init_with_dsn(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, Any] = {}
    monkeypatch.setattr(sentry_sdk, "init", lambda **kw: seen.update(kw))
    assert errors.init("https://k@o.ingest.sentry.io/1") is True
    assert seen["before_send"] is errors.scrub


def test_scrub_removes_personal_keys_and_redacts_tokens() -> None:
    sample = "123456789:AAHdqTcvCH1vGWJxfSeofSAs0K5PALDsaw"
    event = {
        "message": f"failed with token {sample}",
        "user": {"id": 42},
        "request": {"url": "x"},
        "breadcrumbs": [],
    }
    out = errors.scrub(cast(Event, event), {})
    assert out is not None
    assert "user" not in out and "request" not in out and "breadcrumbs" not in out
    assert sample not in str(out)
    assert out["message"] == "failed with token <redacted>"


def test_scrub_keeps_text_without_tokens() -> None:
    out = errors.scrub({"message": "ordinary error 12345"}, {})
    assert out == {"message": "ordinary error 12345"}
