"""Command-line entry points: usage, widget check, preview, and the polling loop's failure path."""

import os
import runpy
import sys
from pathlib import Path
from typing import Any

import pytest

from tgwidgets.modules.monitoring.infrastructure import probes
from tgwidgets.modules.telegram.infrastructure.api import BotApi
from tgwidgets.runtime import cli

WIDGETS = Path(__file__).resolve().parents[1] / "widgets"


@pytest.fixture(autouse=True)
def isolated_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """No real .env, data or build directory is read or written."""
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    for name in ("BOT_TOKEN", "HC_PING_KEY", "SENTRY_DSN", "OWNER_ID"):
        monkeypatch.delenv(name, raising=False)
    return tmp_path


def test_load_env_sets_missing_values_only(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NEW_VALUE", "")
    monkeypatch.delenv("NEW_VALUE")  # restored after the test; load_env writes os.environ
    env = tmp_path / ".env"
    env.write_text('# comment\nNEW_VALUE="abc"\nKEPT=from-file\n', encoding="utf-8")
    monkeypatch.setenv("KEPT", "from-shell")
    cli.load_env(env)
    assert os.environ["NEW_VALUE"] == "abc"
    assert os.environ["KEPT"] == "from-shell"


def test_load_env_ignores_a_missing_file(tmp_path: Path) -> None:
    cli.load_env(tmp_path / "absent.env")


def test_check_accepts_a_shipped_widget() -> None:
    assert cli.check([str(WIDGETS / "dacha.html")]) == 0


def test_check_reports_a_bad_widget(tmp_path: Path) -> None:
    bad = tmp_path / "bad.html"
    bad.write_text("<p>\x00</p>", encoding="utf-8")
    assert cli.check([str(bad)]) == 1


def test_main_without_arguments_prints_usage() -> None:
    assert cli.main([]) == 2


def test_main_check_dispatches(tmp_path: Path) -> None:
    assert cli.main(["check", str(WIDGETS / "dacha.html")]) == 0


def test_main_preview_writes_into_build(tmp_path: Path) -> None:
    src = WIDGETS / "dacha.html"
    assert cli.main(["preview", str(src)]) == 0
    assert (tmp_path / "build" / "preview-dacha.html").exists()


def test_run_without_token_exits_with_usage_error() -> None:
    assert cli.run("dacha") == 2


def test_run_stops_on_interrupt_after_one_poll(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BOT_TOKEN", "42:TEST")
    calls: list[str] = []

    def fake_call(self: BotApi, method: str, **params: Any) -> Any:
        calls.append(method)
        if method == "getMe":
            return {"username": "tester"}
        raise KeyboardInterrupt

    monkeypatch.setattr(BotApi, "call", fake_call)
    with pytest.raises(KeyboardInterrupt):
        cli.run("dacha")
    assert calls == ["getMe", "getUpdates"]


def test_module_entry_point_exits_with_usage_code(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "argv", ["tgwidgets"])
    with pytest.raises(SystemExit) as exc:
        runpy.run_module("tgwidgets", run_name="__main__")
    assert exc.value.code == 2


def test_run_counts_updates_and_failed_polls(monkeypatch: pytest.MonkeyPatch) -> None:
    """The polling loop records update kinds and failed getUpdates calls (0008.22)."""
    from prometheus_client import REGISTRY

    monkeypatch.setenv("BOT_TOKEN", "42:TEST")
    polls = iter(
        [
            [{"update_id": 7, "message": {"text": "salom"}}],
            OSError("network down"),
            KeyboardInterrupt(),
        ]
    )

    def fake_call(self: BotApi, method: str, **params: Any) -> Any:
        if method == "getMe":
            return {"username": "tester"}
        result = next(polls)
        if isinstance(result, BaseException):
            raise result
        return result

    class FakeBot:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        def handle(self, update: dict[str, Any]) -> None:
            return None

    monkeypatch.setattr(BotApi, "call", fake_call)
    monkeypatch.setattr(cli, "WidgetBot", FakeBot)
    monkeypatch.setattr(probes, "serve", lambda *args, **kwargs: None)
    before_msg = REGISTRY.get_sample_value("tgwidgets_updates_total", {"kind": "message"}) or 0
    before_err = REGISTRY.get_sample_value("tgwidgets_telegram_errors_total") or 0

    with pytest.raises(KeyboardInterrupt):
        cli.run("dacha")

    assert (
        REGISTRY.get_sample_value("tgwidgets_updates_total", {"kind": "message"}) == before_msg + 1
    )
    assert REGISTRY.get_sample_value("tgwidgets_telegram_errors_total") == before_err + 1
