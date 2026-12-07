# tg-widgets: rules for people and agents

## Delivery

- `main` changes only through a pull request with green CI. Never push to `main` directly
  (`git config core.hooksPath .githooks` enables the guard).
- Conventional Commits.
- Before a pull request: `uv run ruff format --check .`, `uv run ruff check .`, `uv run mypy`,
  `uv run pytest`. New or changed lines need 80% test coverage (`diff-cover`).
- Dependencies are exact pins plus `uv.lock`. Shared libraries follow the central version policy;
  CI rejects a different version.

## Layout

- `src/tgwidgets/modules/<feature>/{domain,application,infrastructure}`: one folder per feature.
  `domain` imports no framework; `application` depends on `domain` only. Features: `suruv`
  (game in `domain`, Telegram handlers in `application`), `dacha`, `widget`, `state`, `telegram`,
  `preview`, `monitoring`.
- `runtime/cli.py`: process entry point (`python -m tgwidgets`).
- Texts live in `src/tgwidgets/i18n/locales/{uz,ru,en}/bot.ftl`: every key in all three, same
  variables. Default language is `uz`.
- `widgets/`: the HTML the bot sends. Each file must stay under the server limits (`tests/test_widget.py`).

## Behaviour

- `tests/characterization/golden.json` records what the bots send and store. A change that alters
  it is a behaviour change: update the golden only in a commit that says why.

## Safety

- Never commit `.env`, `.session` or plain secrets (see `secrets/README.md`).
- Never log or report tokens, passwords or private messages; no `user_id`/`chat_id` metric labels.
- Monitoring is off unless `HC_PING_KEY` or `SENTRY_DSN` is set; the ping key stays in the URL only.
