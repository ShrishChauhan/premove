# Plan: item mix by the user's slide share (c9 lesson shape D)

- Status: built 2026-12-18. Self-reviewed. Build thread, no Cowork step.
- Source: `plans/research-c9-lesson-structures.md`, the item mix PR. This file calls it shape D. The two futures PR already used the label "c9 PR D" (`plans/c9d-two-futures-lines.md`).
- Follows `plans/c8c-slide-items.md` (c8 PR 4, arm G14).
- Branch: `feat/slide-mix` from main.

## Task
- Each daily build reads the user's slide share from the newest 20 analyzed games.
- Slide share: games with a slow slide over analyzed games. Sudden-loss share: games with an own mistake or blunder over analyzed games.
- The planner splits the own-game core slots between positional and tactical sources by those two shares.
  - Positional sources: the slide item (G14), then `anything_here` quiet items.
  - Tactical sources: conversion misses, better moves, which blunder.
- Slot limits stay. `OWN_GAME_MAX` still caps own-game items. Puzzles still fill the rest.
- Behind the existing `slide_items_enabled` flag. New arm from SHA-256 of `g15/<user>`: mix or fixed.
- One `slide_mix` event per build with analyzed games, in both arms and with the flag off.

## The rule (tests first)
- New pure module `api/src/premove/sessions/slide_mix.py`.
- `slide_share(moves) -> SlideShare(games, slide_games, sudden_games)`. Moves are the unfiltered recent moves.
  - A slide game has one slide or more, found as `slide_items` finds them. A new `slide_games(moves)` in `slide_items.py` shares the run split.
  - A sudden game has an own move classed `mistake` or `blunder`.
- `SlideShare.positional`: slide games over slide plus sudden games, clamped to 15 to 50%. None when both are 0.
- `positional_slots(own_max, fraction, seed)`: own slots times the fraction, rounded up or down at random by the remainder. The random source is `Random(f"g15/{seed}")`, so the puzzle picks keep their own stream. Over many days the mean matches the fraction.
- `mix_arm(user_id)`: mix or fixed.

## Planner
- `PlannerInput.mix: SlideShare | None`. The store fills it. The build clears it unless the flag is on and the arm is mix.
- `compose` with a mix and no focus:
  1. Positional sources take their slot count, slide item first.
  2. Tactical sources take the rest, one per source per round.
  3. If tactical sources run out, positional sources fill. The reverse also holds.
- With a focus, or without a mix, `compose` keeps today's order. A chosen focus wins over the mix.
- `today._build` logs `slide_mix` with `day`, `arm`, `flag`, `applied`, `games`, `slide_games`, `sudden_games` and `positional`. `positional` counts the core items from a positional source.

## Conflicts with the research plan and PR 264
- The research plan rotates positional items across 2 or 3 position types. No position type classifier passed a gate (c9b hints failed). This PR weights counts only. Type rotation waits for a classifier.
- The research plan names a new flag. The task reuses `slide_items_enabled`. So G14 and G15 turn on together. The arms are independent hashes, so each arm still has a control.
- The 15 to 50% clamp applies to the share of own-game slots. At 10 minutes that is 0 to 2 of 3 slots on a given day.
- In the G14 control arm the slide item is cleared. There the positional source is `anything_here` only.

## Metric
- Research metric: slides per game after 4 weeks. The event logs `slide_games` and `games`, so the query reads the share from events.
- Exposure: the first flagged `slide_mix` event per user. Outcome: the change in slide share from that event to the first event 28 days or more later.
- Guard: same-day completion of the daily session in the mix arm is not 3 or more points under fixed.
- Query in `docs/product/growth-retention-and-monetization.md`, after G14.

## Files
- New: `api/src/premove/sessions/slide_mix.py`, `api/tests/test_slide_mix.py`, this plan.
- Changed: `api/src/premove/sessions/slide_items.py`, `types.py`, `compose.py`, `store.py`, `today.py`.
- Tests: `api/tests/test_session_compose.py`. `api/tests/test_sessions_today.py` for the event (DB test, CI runs it).
- Docs: `docs/product/growth-retention-and-monetization.md`, `docs/product/design-notes.md`, `docs/process/session-log.md`.

## Done means
- `uv run pytest api/tests/test_slide_mix.py api/tests/test_slide_items.py api/tests/test_session_compose.py -q -p no:cacheprovider`: pass.
- `uv run ruff format --check` and `uv run ruff check` on touched files: clean.
- `uv run mypy` on touched API files: clean.
- CI green, the DB tests included.

## Size
About 70 lines of rule code, 40 of wiring, 130 of tests, 50 of docs.

## Self-review (docs/process/review-checklist.md)
1. Scope: the item mix PR only. No position types, no web or guest planner change. Pass.
2. Fixed decisions: stored engine classes and evals give the shares. No LLM. The coach path is untouched. Pass.
3. Dependencies: none. No new setting. Pass.
4. License: own code. Pass.
5. Security: no new endpoint. Reads filter by the caller's user id. Pass.
6. Tests: share and weighting tests come before the rule. Pass.
7. Done means: each check has a command and a target. Pass.
8. Size: under 400 changed lines. Pass.
9. No speculative code: no type rotation, no new kind. Pass.
10. Plain language: one rule per bullet. Pass.
11. Docs: named above. Pass.

## Decisions for Shrish
- One flag runs G14 and G15. Option: a second flag `slide_mix_enabled`. Recommendation: keep one flag. The hashes are independent, so both reads stay clean.
- The clamp of 15 to 50% is the research plan's first guess. Recommendation: keep it until the G15 read.

## Risks
- Users with few games get a noisy share. The clamp limits the swing.
- Slide share also moves with opponents and time controls. The fixed arm controls for both.
- More quiet items may lower solve rates. The same-day completion guard watches it.

## New dependencies, services or top-level folders
- None
