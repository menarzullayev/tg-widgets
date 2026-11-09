# Telegram Serverless: measured on 2026-11-09

Bot: @WidgetchiBot (id 9027932660). CLI `@tgcloud/cli` 0.2.0 (published 2026-10-06,
matches the official changelog). Everything below was run with `tgcloud run`
(executes local code on the platform without deploying); nothing was pushed or
migrated, and the bot's webhook stayed unset.

Official docs: [telegram-serverless.md](telegram-serverless.md)
(<https://core.telegram.org/bots/serverless>).

## Blocking finding

The platform rejects `handlers/widget_query` and `handlers/shared_widget_query`:

> Error: "widget_query" is not a valid handlers/ module name. Allowed: message,
> edited_message, stopped_message_generation, … managed_bot.

The allowed list includes `stopped_message_generation` (Bot API 10.3) but no 10.4
update types. Outbound 10.4 **methods** do pass through (`api.answerWidgetQuery`
reached the Bot API and got a real `400 query is too old`), so a bot on
Serverless can send widgets and edit their state, but cannot receive requests
made with `TelegramWidget.request()` today. Inline keyboard buttons
(`callback_query`) are the working substitute.

## Runtime

| Probe | Result |
|---|---|
| Globals present | `TextEncoder`, `Intl`, `WebAssembly`, `crypto` (`subtle`, `randomUUID`) |
| Globals absent | `setTimeout`, `setInterval`, `queueMicrotask`, `structuredClone`, `URL`, `atob`, `performance`, `AbortController`, `Response`/`Request`/`Headers`, `process`, `Buffer` |
| Time zone | UTC |
| Clock | `Date.now()` is frozen during computation (a 30M-iteration loop measured 0 ms) and advances only across I/O. Do not measure or wait with it. |
| Egress | `91.108.58.51`, Amsterdam, AS62041 Telegram Messenger Inc |
| CPU time | 1.6e9 `Math.sqrt` iterations (≈2.9 s) passed, 2.0e9 → `Terminated: CPU timer exceeded`. Limit ≈ 3 s CPU per invocation. Speed ≈ local Node 24 (400M iterations: 707 ms vs 487 ms). |
| Wall time (`run`) | two chained 10 s HTTP waits (20.6 s) passed, three (≈30 s) → HTTP 500. Limit between 20.6 and 30 s. |
| Memory | 4096 × 1 MB `Uint8Array.fill` succeeded; no ceiling found (may not reflect production). |
| Bot API latency | `getMe` 17–26 ms; 10 in parallel 88 ms; 30 in parallel 1193 ms (calls appear queued above ~10). |
| `getWebhookInfo` | `403 Method getWebhookInfo is restricted` (the platform owns the webhook) |
| Outbound `fetch` | api.github.com 52 ms, ipinfo.io 214 ms |
| SQLite | `select 1` 2 ms; `sqlite_version()` and `pragma` → `not authorized` |

Not documented and not found: pricing, production logs, cron/scheduled jobs,
a secrets store, data export.

Third-party measurements (early-access account, not guarantees): a query that
reads more than 50,000 rows fails with `rows_read limit exceeded`; one insert is
capped at 10,000 rows; 32 separate inserts take ~533 ms vs 16 ms in one statement
([dev.to, 2026-10-17](https://dev.to/jabrailkhalil/telegram-serverless-vs-two-vpss-what-the-benchmarks-actually-show-44p8)).

## CLI notes

- On Windows the CLI crashes after a terminated run
  (`Assertion failed: !(handle->flags & UV_HANDLE_CLOSING)`); the run result is
  printed first, so it is cosmetic.
- `TGCLOUD_TOKEN` in the environment takes precedence over `.tgcloud/credentials`
  and is never written to disk.
