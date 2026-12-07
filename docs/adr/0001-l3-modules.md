# ADR 0001: L3 modules per feature

Status: accepted (decision 0007.3 and 0008.17, 2026-12-08).

Each feature lives in `src/tgwidgets/modules/<feature>/` with `domain`, `application` and
`infrastructure` folders. Before the move, characterization tests recorded the behaviour
(`tests/characterization/golden.json`); the move kept it unchanged.
