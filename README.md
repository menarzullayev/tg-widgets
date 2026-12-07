# tg-widgets

A bot that sends Telegram **widgets** (Bot API 10.4, 2026-11-09): small HTML/JS
blocks drawn inside a message. The first one, `widgets/dacha.html`, is an RSVP
card for the 21 November trip: a countdown, a progress bar, "going / not going"
buttons and a live count of people going.

Standard library only: client libraries do not know `sendWidget` yet, so the
bot calls the HTTP API directly.

## How it works

```
/start ──> bot ──sendWidget(is_shared, allow_queries)──> one shared widget
                 sendSharedWidget(widget_id) for everyone after that

tap "Boraman" ──> TelegramWidget.request("go:1") ──> widget_query update
   bot: editMessageWidgetData  chat_data   {"me": true}   this user's answer
        editSharedWidgetData   public_data {"n": 5}       count, same for all
        commit to data/state.json, then answerWidgetQuery("ok")
```

- `public_data` is shared by every copy of the widget; the widget calls
  `watchPublicData()` so the count updates while it is on screen.
- `chat_data` belongs to one message, so each user sees their own choice.
- A user's answer is stored only after the edits succeed. If the HTML changes,
  the bot creates a new shared widget, because a widget's code is fixed.
- In production, widgets work **only in the private chat with the bot** for
  now. Groups, inline mode and forwards work on the test server.

## Run

```bash
cp .env.example .env        # put the @BotFather token into BOT_TOKEN
python -m tgwidgets run
```

## Develop

```bash
python -m pytest -q                              # tests
python -m tgwidgets check widgets/*.html         # 32 KB raw / 4 KB zlib-9 limits
python -m tgwidgets preview widgets/dacha.html   # build/preview-dacha.html, stub TelegramWidget
```

The preview checks layout and logic in a normal browser. It does not enforce the
widget sandbox, so anything outside the profile in
[docs/telegram-widgets.md](docs/telegram-widgets.md) (no `input`, no `vh`, no
network, no keyboard) is still the author's job.

## Develop

```powershell
uv sync --all-groups
uv run ruff check .
uv run mypy
uv run pytest -q
```

## Monitoring

Both are off unless their variable is set (see `.env.example`):

- `HC_PING_KEY`: Healthchecks.io heartbeat for the `tg-widgets-bot` check.
- `SENTRY_DSN`: error reporting with tokens and personal data removed.

## Documentation

- [AGENTS.md](AGENTS.md): rules for people and agents (CLAUDE.md imports it).
- [docs/architecture](docs/architecture/overview.md), [docs/adr](docs/adr), [docs/runbooks](docs/runbooks).
- [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md), [CHANGELOG.md](CHANGELOG.md).
