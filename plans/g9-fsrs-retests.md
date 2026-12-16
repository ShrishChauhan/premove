# Plan: G9, FSRS sibling re-tests

- Status: part 1 merged (PR 244). Part 2 built 2026-12-17 on `feat/fsrs-retests-planner`.
- Session: G9 (Phase G), build loop worktree.
- Branch: `feat/fsrs-retests` (part 1). Part 2 branches from main after part 1 merges.
- Date: 2026-12-17

## Goal
- Row G9: missed patterns return as sibling re-tests on an FSRS schedule. The grade comes from correctness plus think time against E5.
- Done means: planner tests cover due re-tests. A re-test always uses a sibling, never the same board.
- Deps: G7 (`sibling_puzzles`, `puzzle_keys`) and G8 (the planner picks by predicted success).

## What exists
- D6 and D20 returns (`sessions/returns.py`): the same item comes back. Hint step 3 after 3 days, a sure miss after 7, a guessed solve after 2. The planner puts the due return first in the core.
- D18 left-off item: the last end card's position opens the session.
- G7 `sibling_puzzles(conn, user, seed, target, day, exclude)`: up to 10 puzzles that share a detector theme and the phase, within 200 of the target. Puzzles from the user's sessions of the last 180 days stay out.
- H1b (`ml/model-cards/fsrs-replay.md`): FSRS-6 written by hand. On implicit attempts it predicts 89% recall where players find 74%. The card says: do not read FSRS default recall as success odds. Revisit once users repeat items over weeks.

## Definitions
- A missed pattern: a detector theme (`premove_chess.themes.tag_line` on the item's position and solution) of an item the user missed.
- A miss: the user's first try at an item is not correct. The API refuses a correct try with a hint, so a hinted solve is a miss. Skips and watched D23 examples do not count. This is G8's rated-attempt rule.
- A card: one row per user and theme. It holds the FSRS state and the due day.
- A review: any later first try at an item whose detector themes hold a theme with a card. This is H1b's definition: a new position with the same motif. A re-test is one such item that the planner placed because the card was due.

## Grade (pure, `sessions/retests.py`)
FSRS grades are Again 1, Hard 2, Good 3, Easy 4.
- Not correct: Again.
- Correct within the expected time: Easy.
- Correct within 3 times the expected time: Good.
- Correct and slower: Hard.
- Expected time: `EXPECTED_MOVE_MS` (5,000 ms) times the solver's moves in the solution line.
- Why 5 s per move: the E5 card's eval-gap heuristic gives a critical position 0.33 of the move budget. A 10+0 rapid game has a 15 s budget. 0.33 times 15 s is about 5 s. A puzzle has one winning line, so it is a critical position.
- Why not the E5 LightGBM model: its inputs are a game clock, both ratings and the line search fields of a game move. A training item has no clock and no uploaded line search. The worker does not serve the model to the API. The heuristic share is E5's own baseline, so the grade still rests on E5. See decision 1.

## Schedule (pure)
- Shared FSRS-6 code: `packages/chess-core-py/src/premove_chess/fsrs.py`. It moves out of `premove_ml.fsrs_replay`, which then imports it. The API cannot import `premove_ml`. This is how G8 shares `item_elo`.
- New card on a miss: `first_state(Again)`.
- Review: `review(s, d, t, grade)` with t the whole local days since the last review. A same-day review uses FSRS's short-term rule.
- Interval: the days until recall falls to 90%. With R 0.9 FSRS-6 gives exactly S days. Rounded, at least 1 day and at most 30 days (`MAX_DAYS`).
- The cap answers H1b. FSRS default weights overrate recall, so a long interval could hide a weak pattern for months. 30 days keeps it in view.
- A pass on a theme with no card does nothing. Only a miss opens a card. A card never closes. At the cap it returns monthly.

## Library choice: hand code, not py-fsrs
- Reuse the H1b code. It covers all four grades, the short-term rule and the 21 default weights. Its tests already pass.
- py-fsrs (`fsrs` on PyPI, 6.3.4): MIT licence, copyright 2022 Open Spaced Repetition. Runtime dependency `typing-extensions`. The optimizer extra needs torch. Licence check: pass.
- Not added. It computes the same formulas as the 50 lines we have. A second FSRS would then disagree with H1b's replay in small ways. The optimizer is the reason to add it later, once real reviews exist, and torch is too heavy for the API image.
- So no new dependency.

## Store (part 1 migration, single head)
New table `retest_cards`:

| Column | Type | Rule |
|---|---|---|
| user_id | uuid | References `users`, cascade on delete. Primary key with `theme` |
| theme | text | A detector theme |
| seed_item_id | uuid | The newest missed item of the theme. References `items`, cascade |
| stability | double | Greater than 0 |
| difficulty | double | 1 to 10 |
| reviews | int | Not negative. Reviews after the first miss |
| lapses | int | Not negative. Misses after the first one |
| reviewed_on | date | The user's local day of the last miss or review |
| due_on | date | After `reviewed_on` |

- A user table: deletion cascades, `privacy/tables.py` lists it, the export includes it.
- Merge origin/main right before the migration and again before the PR. `alembic heads` must show one head.

## Recording (part 1, `save_attempt`)
- After a new rated attempt that is the user's first try at the item, `retests.record` runs.
- It tags the item's themes. For each theme with a card it applies the grade and the new due day. A miss also moves the seed to this item.
- For each theme with no card, a miss inserts a new card.
- Locks: the card rows `FOR UPDATE`, after G8's user and item locks. One order everywhere.
- The day is the session's `scheduled_for`, the user's local day.
- No new route and no schema change, so no API client change.

## Due re-tests in a session (part 2)
- `load_inputs` reads the user's cards with `due_on <= day`, earliest due first, then theme. At most 2 cards.
- Seed keys: a puzzle seed reads its `puzzle_keys` row. An own-game seed runs `similarity_keys` with the full move number from its ply. The seed keys narrow to the card's theme, so every sibling shares it.
- Per card, one `sibling_puzzles` call at the core target, with `exclude` the seed puzzle.
- `PlannerInput.retests`: per due card, the theme, the seed position, the seed puzzle id and the siblings, best first.
- `compose` takes at most one re-test per session, as a core puzzle. It is the first sibling whose puzzle and position are new to the session and differ from the seed.
- Order in the core: the D6 or D20 return first, then the re-test, then own-game items and puzzles.

## How re-tests and D20 returns fit
- A D20 or D6 return shows the same board on a fixed day. It tests memory of that answer.
- A re-test shows a sibling on the FSRS day. It tests the pattern.
- A return is a second try at its item. The card counts only first tries, so a return never grades a card.
- Both can sit in one session. Each takes one core slot. At 5 minutes that fills the core of 2.

## Never the same board
- `sibling_puzzles` drops the seed puzzle and every puzzle from the user's sessions of the last 180 days.
- `compose` drops a sibling whose position equals the seed's position or one already in the session.
- Tests in part 2: a seed puzzle among the siblings is skipped. A sibling with the seed's position is skipped.

## Split
- Part 1 (this PR): `premove_chess.fsrs`, the grade and schedule rules, `retest_cards`, recording in `save_attempt`.
- Part 2 (after merge): due cards in `load_inputs`, `PlannerInput.retests`, the planner pick and its tests.
- Both together come to about 480 code lines. Over 400, so two PRs.

## Steps, part 1 (tests first)
1. `packages/chess-core-py/tests/test_fsrs.py`: the H1b formula tests move here, plus the interval at 90% and its bounds.
2. `premove_chess/fsrs.py`. `premove_ml.fsrs_replay` imports it. `ml/tests/test_fsrs_replay.py` keeps its replay tests.
3. `api/tests/test_retests.py` (pure): the grade bands, expected time by move count, a new card on a miss, the next state after a pass and a lapse, the due day bounds.
4. `sessions/retests.py` pure rules.
5. Merge origin/main. Model `RetestCard`, migration `retest_cards`, privacy table entry.
6. `api/tests/test_retest_store.py` (Postgres, CI): a miss opens a card per theme. A later pass reviews it and moves the due day. A miss lapses it and moves the seed. A second try, a skip and a watched example do nothing. A pass on a theme with no card does nothing. Schema checks reject a bad stability, difficulty and due day.
7. `retests.record` and the call in `save_attempt`.

## Steps, part 2 (tests first)
1. `api/tests/test_session_compose.py`: a due re-test takes a core slot after a return. At most one per session. The seed puzzle and the seed position are skipped. No due card leaves the golden session unchanged.
2. Types, compose and store changes. Postgres test for the due read in CI.

## Done means
- `uv run pytest -q -p no:cacheprovider packages/chess-core-py/tests/test_fsrs.py ml/tests/test_fsrs_replay.py api/tests/test_retests.py`: pass.
- `uv run ruff format --check .`, `uv run ruff check .`, `uv run mypy api`, `uv run mypy ml/src ml/tests packages/chess-core-py`: pass.
- `uv run alembic heads`: one head. CI runs upgrade, downgrade, upgrade, the model match test and the Postgres tests.
- Part 2: planner tests cover due re-tests.

## Not in scope
- Screen changes: design is on hold. A re-test looks like any core puzzle.
- Fitting FSRS weights. That needs weeks of real reviews.
- The E5 LightGBM model for training items.

## Size
- Part 1: about 330 code lines planned. Built: 384 changed code lines (FSRS module 69 in and 49 out of ml, rules 77, store 82, model and migration 99, wiring 8). Tests 355 lines.
- Part 2: about 150 code lines.

## Dependencies
- None. py-fsrs checked and not added (see Library choice).

## Docs
- `docs/reference/schema-v1.md` (the table), `docs/reference/data-deletion.md` (the table), `ARCHITECTURE.md` (sessions and chess-core-py rows), `docs/product/design-notes.md` (one line), `docs/process/session-log.md` (one line), `plans/phase-g-h-rows.md` (row G9 state).

## Decisions for Shrish
1. Expected time. Options: (a) 5 s per solver move from E5's heuristic share, (b) the user's own median time on solved first tries, (c) wait for the E5 model to run on training items. Recommendation: (a) now. Revisit with (b) once users have 50 solved tries.
2. Interval cap. Options: 30 days, 60 days, none. Recommendation: 30 days, because H1b showed FSRS defaults overrate recall.
3. Reviews from any item with the theme, or only placed re-tests. Recommendation: any first try, as H1b defined a review. It needs no marker on items.

## Self-review (docs/process/review-checklist.md)
1. Scope: row G9 only, split in two PRs. No screen change. Pass.
2. Fixed decisions: Python API, Postgres, no client database access. Pass.
3. Dependencies: none. py-fsrs licence checked (MIT) and the reason not to add it is given. Pass.
4. License: FSRS formulas from the public wiki, written by hand in H1b. No code copied. Pass.
5. Security: no new endpoint. The attempts route keeps its auth check. Card reads filter by `user_id`. No secrets. Pass.
6. Tests: named above. Pure tests come first. Pass.
7. Done means: each check has a command. Pass.
8. Size: two PRs, each under 400 code lines. Pass.
9. No speculative code: no weight fitting, no new kind, no screen field. Pass.
10. Plain language, with decisions and recommendations. Pass.
11. Docs: listed. Pass.

## Part 2 build notes
- Open choices taken as recommended: 5 s per move, a 30-day cap, any first try at the theme reviews the card.
- Seed keys: a puzzle seed reads its `puzzle_keys` row. A puzzle with no keys row yet falls back to keys from its position, like an own-game seed. An own-game seed sets the move number from its ply.
- `load_inputs` runs ten queries plus one per due card. The tenth is the due card read.
- The second card is a fallback. Compose tries it only when the first card has no usable sibling.
- Own-game core slots shrink so the return and the re-test fit. At 10 minutes the core keeps 4 regular items.
- `_arrange` may still reorder the core to avoid equal neighbors. The return and re-test come first unless that rule moves them.

## Part 2 self-review (docs/process/review-checklist.md)
1. Scope: part 2 of row G9 only. No screen, route or schema change. Pass.
2. Fixed decisions: Python API and Postgres. The planner stays pure. Pass.
3. Dependencies: none. Pass.
4. License: no copied code. Pass.
5. Security: no new endpoint. The today route keeps its auth check. The card read filters by `user_id`. Pass.
6. Tests: compose tests first (a re-test after a return, one per session, seed puzzle and seed position skipped, a used position skipped, the second card as fallback). A pure seed-keys test. A Postgres due-read test in CI. The golden session has no card and stays the same. Pass.
7. Done means: ruff, mypy and pytest commands above. CI runs the Postgres tests. Pass.
8. Size: about 150 code lines. Pass.
9. No speculative code: no new kind, no screen field, no flag. Pass.
10. Plain language. No open decision. Pass.
11. Docs: `ARCHITECTURE.md` (sessions row), `docs/product/design-notes.md`, `docs/process/session-log.md`, `plans/phase-g-h-rows.md` (row G9). Pass.
