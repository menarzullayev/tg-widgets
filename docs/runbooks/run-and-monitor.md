# Run and monitor

1. `cp .env.example .env` and set `BOT_TOKEN` (never commit `.env`).
2. `uv sync --frozen --all-groups` then `uv run python -m tgwidgets run suruv` (or `dacha`).
3. Optional: `HC_PING_KEY` starts the heartbeat to the `tg-widgets-bot` check (period 2 min,
   grace 3 min in the Healthchecks UI). A silent bot (no Telegram call for 5 min) reports `/fail`.
4. Optional: `SENTRY_DSN` reports ERROR logs; tokens and personal data are removed before sending.
5. Widgets are checked before deploy: `uv run python -m tgwidgets check widgets/*.html`.
