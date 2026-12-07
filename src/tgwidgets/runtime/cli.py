"""Usage:
python -m tgwidgets run [suruv|dacha]  long polling, token from .env (BOT_TOKEN)
python -m tgwidgets check FILE...    widget size check, as the server counts it
python -m tgwidgets preview FILE     browser preview with a stub TelegramWidget
"""

from __future__ import annotations

import logging
import os
import time
from pathlib import Path
from typing import Any

from tgwidgets.modules.dacha.application.bot import WidgetBot
from tgwidgets.modules.monitoring.application import monitoring
from tgwidgets.modules.state.infrastructure.store import Store
from tgwidgets.modules.suruv.application.bot import SuruvBot
from tgwidgets.modules.telegram.infrastructure.api import ApiError, BotApi
from tgwidgets.modules.widget.domain.widget import MAX_COMPRESSED_BYTES, WidgetError, check_html

ROOT = Path(__file__).resolve().parents[2]  # repository root: src/tgwidgets/__main__.py
UPDATES = ["message", "widget_query", "shared_widget_query"]


def load_env(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text("utf-8").splitlines():
        key, sep, value = line.partition("=")
        if sep and not line.lstrip().startswith("#"):
            os.environ.setdefault(key.strip(), value.strip().strip('"'))


def check(files: list[str]) -> int:
    bad = 0
    for f in files:
        try:
            raw, packed = check_html(Path(f).read_text("utf-8"))
            print(f"OK   {f}: {raw} B, {packed}/{MAX_COMPRESSED_BYTES} B zlib-9")
        except WidgetError as e:
            print(f"FAIL {f}: {e}")
            bad += 1
    return 1 if bad else 0


def run(app: str = "suruv") -> int:
    load_env(ROOT / ".env")
    token = os.environ.get("BOT_TOKEN")
    if not token:
        print("BOT_TOKEN is not set: put it into .env (see .env.example)")
        return 2
    api = BotApi(token)
    me = api.call("getMe")
    logging.info("running %s as @%s", app, me["username"])
    if app == "dacha":
        bot: WidgetBot | SuruvBot = WidgetBot(
            api, Store(ROOT / "data" / "state.json"), ROOT / "widgets" / "dacha.html"
        )
    else:
        owner = os.environ.get("OWNER_ID")
        bot = SuruvBot(
            api,
            Store(ROOT / "data" / "suruv.json"),
            ROOT / "widgets" / "suruv.html",
            owner_id=int(owner) if owner else None,
        )
    offset: int | None = None
    last_ok = [time.time()]
    monitoring.start(os.environ, lambda: last_ok[0], time.time)
    while True:
        try:
            updates: list[dict[str, Any]] = api.call(
                "getUpdates", offset=offset, timeout=10, allowed_updates=UPDATES
            )
            last_ok[0] = time.time()
        except (ApiError, OSError) as e:
            logging.warning("getUpdates failed: %s", e)
            updates = []
        for u in updates:
            offset = u["update_id"] + 1
            try:
                bot.handle(u)
            except Exception:
                logging.exception("update %s failed", u["update_id"])
        for step in ("tick", "flush"):
            fn = getattr(bot, step, None)
            if fn:
                try:
                    fn()
                except Exception:
                    logging.exception("%s failed", step)


def main(argv: list[str]) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if argv[:1] == ["check"] and argv[1:]:
        return check(argv[1:])
    if argv[:1] == ["run"]:
        return run(argv[1] if argv[1:] else "suruv")
    if argv[:1] == ["preview"] and argv[1:]:
        from tgwidgets.modules.preview.presentation.preview import build

        src = Path(argv[1])
        print(build(src, ROOT / "build" / f"preview-{src.stem}.html"))
        return 0
    print(__doc__)
    return 2
