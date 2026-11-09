# Suruv.ai: spec

A shared-flock widget for the "Bir piyola choy ustida" group, built on the
group's running joke about "qo'y boqish sirlari" (secrets of sheep herding).
Decisions below were agreed with the owner on 2026-11-09.

## Concept

One flock for the whole group. Members collect feed locally inside the widget,
then hand it in to the shared pen. Feed fattens the flock; enough feed brings
newborn lambs. Random events threaten the flock and the group defends it
together.

## Decisions

| Area | Decision |
|---|---|
| Name | **Suruv.ai** (startup parody: "AI agents herd sheep") |
| Group visibility | Wait for widgets in groups: build and try them on the Telegram **test server** first; production is private-chat-only today |
| Core loop | **Local play + hand-in**: feed is collected inside the widget without a round trip; the "Topshirish" (hand in) action sends the batch to the bot |
| Session length | Anytime, for hours, especially on first sight |
| Mechanics | Feeding, births, random events, ranking and titles |
| Local play | Grass clicker; shearing by horizontal drag; chasing wolves during events; an upgrade shop |
| Lambs | **Numbers only** (#24, #25...). Never named after members: the owner considers that disrespectful |
| Events | Soft and collective: a wolf opens a defence window; enough defenders mean no loss, otherwise 1-2 sheep run off and may come back |
| Ranking | Total contribution, daily streak, heroism in events, lambs born from one's contribution |
| Fairness | Open "hacker" mode: the bot caps hand-ins against elapsed time and a daily limit; anyone who exceeds them gets the "Haker cho'pon" title |
| Backend | Own server (Python bot from this repo) so the hand-in works inside the widget via `widget_query`; Serverless cannot receive it yet (see serverless-measurements.md) |
| Hosting | This PC during development, then the team's server |
| Test account | Later: the owner creates the test-server account and test bot |
| Visual style | Undecided: four prototypes (group jokes, kawaii, retro pixel, minimal) are reviewed as real widgets in Telegram first |

## Constraints that shape the design

- Widget code is fixed after sending; only state changes. Layout changes need a
  new shared widget.
- Shared state (`public_data`, 1024 bytes) holds the flock: size, feed level,
  active event, top of the ranking. It can be edited at most once per second,
  so hand-ins are coalesced.
- Chat state (`chat_data`) holds the viewer's own totals; local progress lives
  in `localStorage` (per message, per device).
- 32 KB HTML / 4 KB after zlib-9 per widget; no network, no keyboard, no `vh`,
  no forms. Requests: 1-64 bytes, at most 5 per 5 s per user, one in flight,
  answered within 15 s.
