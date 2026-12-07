# Changelog

Format: [Keep a Changelog](https://keepachangelog.com/). Releases come from Conventional Commits.

## Unreleased

### Added
- Fluent messages in Uzbek (default), Russian and English.
- Healthchecks.io heartbeat (`HC_PING_KEY`) and Sentry error reporting (`SENTRY_DSN`); both off when unset.
- sops + age wiring with the shared public key; `secrets/` template.

### Changed
- Code moved to L3 `modules/<feature>/` layers; behaviour unchanged (golden record).
- Package moved to `src/tgwidgets` (earlier in this unreleased series).
