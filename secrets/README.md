# Secrets

Real values are encrypted with sops + age into `secrets/*.sops.yaml` (`.sops.yaml` holds the shared
public recipient). The private key is never in the repository, a chat or a log.

- Template: `tg-widgets.sops.yaml` (currently unencrypted and empty: encryption is BLOCKED until the
  owner encrypts the real values).
- Keys used by the bot: `BOT_TOKEN`, `HC_PING_KEY`, `SENTRY_DSN`, `OWNER_ID`.
- Userbot session files, if any, stay outside the package and are never committed.
