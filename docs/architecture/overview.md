# Architecture

Two bots share one process layout (`python -m tgwidgets run [suruv|dacha]`):

- `dacha`: RSVP widget. `modules/dacha/application/bot.py` answers Telegram updates and stores
  state through `modules/state`.
- `suruv`: shared flock game. Pure rules in `modules/suruv/domain/game.py`; handlers in
  `modules/suruv/application/bot.py`.
- `telegram`: the Bot API client (plain HTTP, standard library only).
- `monitoring`: heartbeat and Sentry, started from `runtime/cli.py`.

Dependencies point inward: `application` uses `domain`; `infrastructure` implements the
ports the application needs.
