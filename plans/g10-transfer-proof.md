# Plan: G10, transfer proof

- Status: built 2026-12-17. PR open, waits for review.
- Row: G10 in `plans/phase-g-h-rows.md`. Deps: H2 (`plans/h2-transfer-noise.md`, card `ml/model-cards/transfer-noise.md`).
- Branch: `feat/transfer-proof` from main.
- Date: 2026-12-17

## Goal
- Reworks the D7 transfer check (`plans/d7-transfer-check-and-polished-goblet-of-*.md`). That plan was deferred and never built.
- Per-family miss rate in real games, before and since training starts. The H2 noise floor and minimum games gate any direction. No verdict before week 3.
- Randomized order between two leak families with close scores. The draw is logged.
- The Monday recap reaches the user through the D25 Monday column. Design is on hold, so no new screen and no new field.
- Done means: a golden recap for a fixture user. The noise, sample and lag rules have tests.

## What exists
- D25 `GET /focus/column` builds the Monday column and logs one `monday_column` event per local Monday, in both arms. Its `watch` line names one idea to watch.
- H2 counts implicit attempts in real games (`premove_ml.implicit_attempts`): the opponent's move lost 10 points or more, the position is critical, the tagger finds the theme on the best line, and the move found it when it lost under 5 points.
- `move_analysis` holds every ply with its classification, tags (`criticality:critical`) and the first engine line.
- `concepts.store.rated_games` reads the rated flag. D9, D22 and D25 count rated games only.
- `sessions.status = 'completed'` marks a completed session. Daily rows have no guest upload and no card key.
- The H2 card: one user cannot prove transfer in 8 weeks. Per-user text reports direction and sample only. No CUPED. Cohort claims need 500 users per arm.

## Rules (pure, `api/src/premove/focus/transfer.py`)
- Families: `fork`, `pin`, `hangingPiece`. These are the H2 themes, so the H2 floor applies to them.
- A chance: an owner move in an analyzed rated game, after an opponent mistake or blunder, in a critical position. Its families are the tagger's themes on the first 8 moves of its first engine line. Found: the move is graded good. Same rules as H2.
- Training start: the local day of the first completed daily session. No start, no recap.
- Week: `ceil(days from start to the Monday / 7)`. Week 0 on the start day.
- Windows: before is the 28 days before the start. Since is from the start to the Monday, at most the newest 28 days. Each reads at most the newest 100 analyzed games.
- Verdict per family, in this order:
  1. `too_early`: week under 3.
  2. `too_few`: either window has under 4 rated games, or under 5 chances of the family.
  3. `unclear`: the change in miss rate is at most the noise floor.
  4. `fewer` or `more`: the change is over the noise floor. Direction only.
- Noise floor: the H2 95th percentile of one player's absolute change, by the smaller window's chances. 5 to 9 chances: 63.1 points. 10 to 21: 37.3. 22 or more: 26.5. These are the H2 bucket medians.
- Leak order: families with a chance in either window, most misses since the start first, then library order.
- Close scores: the top two differ by at most 1 miss. Then SHA-256 of `g10/<user id>/<Monday>` decides. An odd first byte swaps them. `order` is `ranked`, `swapped`, or `fixed` when not close.
- Text, templates only, no LLM, never a cause: "One idea to watch: forks. Since you started, you found 3 of 7 fork chances in rated games. In the 4 weeks before, you found 2 of 6. No clear change yet."
  - `too_early`: "The recap reads a change from your third week."
  - `too_few`: "Too few chances to read a change yet."
  - `unclear`: "No clear change yet."
  - `fewer` and `more`: "You miss fewer of them now. One player's games show a direction, not proof."

## API (`focus/transfer_store.py`, `focus/router.py`)
- `training_start(conn, user_id)`, `window(conn, user_id, start, end)`, `transfer_recap(conn, user_id, zone, day)`.
- `GET /focus/column` builds the recap on a Monday. The first family's line replaces the column's `watch` line. The `monday_column` event gains `transfer`: week, order, games per window and each family's verdict and counts. Null with no recap.
- No new route, field or migration. The API client does not change. `CurrentUser` stays on the route. Every query filters by the caller through `linked_accounts` or `sessions.user_id`.

## Tests (first)
- `api/tests/test_focus_transfer.py`, pure:
  - Lag: week 2 is `too_early` even with a big drop. Week 3 gives a verdict. Week edges at 14 and 15 days.
  - Sample: 3 games or 4 chances give `too_few`. 4 games and 5 chances pass.
  - Noise: a change at the floor is `unclear`, just over is `fewer` or `more`. Each floor bucket edge.
  - Chances: no opportunity, not critical or no theme give no chance. A fork line counts for `fork`.
  - Order: a gap of 2 misses stays fixed. Close scores swap on an odd draw. The draw is stable.
  - Text: singular, none came up, each verdict.
  - Golden: a fixture user's two windows build `api/tests/fixtures/transfer/golden_recap.json`.
- Same file, database (CI): a Monday with a training start logs `transfer` and the watch line reads the recap. A user with no completed session logs null.
- `api/tests/test_focus_column.py`: the logged props gain `transfer: null`.

## Size
- Planned about 230 lines of code. Built 375 with docstrings: transfer 250, store 115, router 10. Tests 410, docs and the regenerated client extra.

## Dependencies
- None.

## Docs
- `ARCHITECTURE.md`: the focus module row names `transfer`.
- `docs/product/growth-retention-and-monetization.md`: the order arm and its query.
- `docs/reference/glossary.md`: transfer chance.
- `docs/product/design-notes.md`, `docs/process/session-log.md`: one dated line each.
- `plans/phase-g-h-rows.md`: the G10 row only.

## Done means
- `uv run pytest -q --tb=short -p no:cacheprovider api/tests/test_focus_transfer.py -k "not db"` passes. Database tests run in CI.
- `uv run ruff format --check .` and `uv run ruff check .` pass.
- `uv run mypy api` and `uv run mypy ml/src ml/tests packages/chess-core-py` pass.
- CI green on the PR.

## Self-review (docs/process/review-checklist.md, plan review)
1. Scope: pass. Only G10. No screen, no push, no planner change.
2. Fixed decisions: pass. The engine and the tagger certify each chance. No LLM.
3. Dependencies: pass. None.
4. License: pass. Our own tagger and rules.
5. Security: pass. No new endpoint. The column route keeps `CurrentUser`. Queries filter by the caller.
6. Tests: pass. Lag, sample, noise and order rules first, then the golden.
7. Done means: pass. Commands named.
8. Size: pass. 375 code lines with docstrings, under 400.
9. No speculative code: pass. One pure module, one store, one route change.
10. Plain language: pass. Decisions below.
11. Docs: pass. Listed above.

## Decisions for Shrish
1. Surface. Options: (a) the recap line replaces the column's watch line (built). (b) a new `recap` field and a web line. Recommendation: (a). Design is on hold, and the watch line already names one idea. A user with no column sees no recap.
2. Families. Options: (a) fork, pin, free piece, as H2 (built). (b) every tagger theme. Recommendation: (a). The noise floor exists only for these three.
3. Floor buckets. Options: (a) by the smaller window's chances, at the H2 bucket medians (built). (b) by games per week, as H2 grouped. Recommendation: (a). The card says variance comes from few attempts. Half of each H2 bucket had fewer attempts, so (a) is slightly lenient. The floors are wide anyway.
4. Order draw. Options: (a) per user and Monday (built). (b) per user for 4 weeks. Recommendation: (a) for now. The watch line changes no training. Switch to (b) once a family steers sessions.
