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

## v1 parameters (src/tgwidgets/suruv.py)

| Parameter | Value |
|---|---|
| Starting flock | 12 |
| Feed per lamb | 50 × flock (600 at 12 sheep) |
| Hunger | the flock eats 2% of a lamb's feed per hour |
| Hand-in cap | 300 + 60 per second since the member's previous hand-in (counting at most 2 h) |
| Daily cap | 20,000 feed per member (Tashkent day) |
| Defence cap | 60 per hand-in, counted only while an event is on |
| Wolf event | 10 min, needs 2-5 defenders (30% of members active in the last day); a random chance of 1/40 per loop tick after a 3 h cooldown; the owner can start one with `/bori` |
| Lost sheep | 1-2 when defence fails; they come back after 24 h |
| Titles | Cho'pon bola → Cho'pon (500) → Tajribali cho'pon (2,000) → Ustoz cho'pon (10,000); the leader is Bosh cho'pon 👑; anyone over a cap is Haker cho'pon 🕶️ for good |
| Badges in the top five | 🔥 longest streak, 🛡 most defence, 🍼 most lambs, 🕶 hacker |
| Local upgrades (widget) | O'roq +1 per tap (40 × level), It +1 per 5 s (120 × level), Sug'orish +5 per shear (80 × level); shearing gives 10 every 20 s |

Run with `python -m tgwidgets run suruv`; `OWNER_ID` in `.env` enables `/bori`.
