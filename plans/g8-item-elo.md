# Plan: G8, item Elo

- Status: part 1 merged (PR 241). Part 2 PR open (2026-12-17).
- Session: G8 (Phase G), build loop worktree.
- Branch: `feat/item-elo` (part 1). `feat/item-elo-planner` (part 2), from main after part 1 merged.
- Date: 2026-12-17

## Goal
- Row G8: per-item Elo with puzzle-rating priors. A success target with arms 70, 80 and 90. The planner picks items by predicted success.
- Done means: the offline AUC and calibration of the product rule match H1. The golden session is updated.
- "Match H1" means: replayed on H1 data, the product rule gives H1's single-concept Elo numbers (AUC 0.655, calibration error 0.41 points). It does not mean beating the 0.72 gate. H1 missed that gate, and item Elo cannot change it on H1 data, where each position is seen once.

## What H1 says
- H1a (`ml/model-cards/learner-models.md`): single-concept Elo is the simplest model with a gain. Step K / (1 + 0.05 n), K 0.2 in logit units. The skill is an offset on a rating prior. Per-theme offsets add nothing.
- H1b: no forgetting on implicit attempts. Not used here. G9 owns re-tests.
- H4: the Maia-2 probability of the solution ranks puzzle difficulty with rho -0.47. It is a prior for own-game items once H3 part 2 runs Maia-2 in the product. Not in scope: a seam only.

## The rule (`packages/chess-core-py/src/premove_chess/item_elo.py`, new, pure)
- Elo scale: 400 points is a factor of 10 in the odds. `expected(user, item) = 1 / (1 + 10 ^ ((item - user) / 400))`.
- One logit unit is 400 / ln 10, about 173.7 points. So H1's K 0.2 is about 34.7 points.
- `update(user, item, solved)`: error = solved - expected. The user gains `step(K_USER, n_user) * error`. The item loses `step(K_ITEM, n_item) * error`. Each count grows by one.
- `step(k, n) = k / (1 + 0.05 n)`: the uncertainty rule of Elo for education (Pelanek, 2016), as in H1a.
- K_USER is 0.2 logit (H1a's pick). K_ITEM is 0.1 logit, the smallest value in H1a's grid. H1 data cannot tune it: each position there is seen once. Puzzle priors come from many Lichess plays, so a smaller item step suits them.
- The API and the ML check import this one function. Python only: the guest planner in the browser has no stored ratings.

## Where ratings live (part 1 migration, single head)
- `users.elo_offset` (real, default 0) and `users.elo_attempts` (int, default 0, not negative). The user's rating is the prior plus the offset. The prior is the median of the newest 20 game ratings, else 1500, as today. New games move the prior, and the offset stays. This is H1a's structure.
- `items.elo` (real, NULL until the first rated attempt) and `items.elo_attempts` (int, default 0). A check keeps `elo IS NULL` exactly when the count is 0. The item's rating is `elo`, else its prior.
- Item prior seam, `item_prior(rating)` in `sessions/item_rating.py`: the puzzle rating for puzzles, None for own-game items. H3 part 2 adds the Maia-2 prior there. An item with no prior is not rated.
- Columns, not new tables: user deletion and export already cover `users` and `items`. No privacy change.
- Merge origin/main right before the migration, and again before the PR. `alembic heads` must show one head.

## Which attempts update ratings
- `save_attempt` calls `rate_attempt` after a new attempt row. A retry inserts nothing, so it rates nothing.
- Rated: the user's first attempt on the item, not skipped, not a watched D23 example, on an item with a prior. Daily and card sessions both count, as in today's estimate.
- Solved is `attempts.correct`. The API already refuses a correct attempt with a hint, so a hinted try is a miss. Part 2 switches the planner to the stored ratings.
- Locks: the user row, then the item row, `FOR UPDATE`. One order everywhere, so two users on one puzzle cannot deadlock.

## Offline check (`ml/src/premove_ml/item_elo_check.py`, new)
- Loads H1 data with `learner_models.load` and the rating prior with `rating_logits`, as H1a does.
- Replays every attempt through `premove_chess.item_elo.update`. The item is the prior turned into points, with item K 0, since H1 has no item term. The user starts at offset 0.
- Scores November with `auc`, `log_loss` and `calibration_error`. Compares with H1a's single-concept Elo: AUC within 0.001, calibration within 0.1 points. Prints and writes `ml/data/learner/item-elo-check-v1.json`.
- Laptop run: about 118,000 rows, one pass, no tuning grid. A few seconds and well under 1 GB.

## Part 2 (next PR, after part 1 merges)
- `sessions/success_target.py`: arms 70, 80 and 90 per user from SHA-256 of `g8/<user>`, first byte mod 3. `SUCCESS_TARGETS = (0.70, 0.80, 0.90)` is the config value. It replaces `CORE_SUCCESS = 0.85`. No trial window: the arm holds while the rule runs.
- The store reads the user rating as prior plus offset, and each pool puzzle's rating as `items.elo`, else the puzzle rating. `compose` takes the target. Core puzzles pick the item whose predicted success is nearest the target. Stretch stays at 50%. Warm-up and close stay easier than core.
- Every rated attempt in a daily session writes one `success_target` event in all arms: arm, predicted success before the update, solved.
- Metric query in `growth-retention-and-monetization.md`: per arm, the solve rate, the mean predicted success, and next-day return.
- The golden session test in `test_session_compose.py` gets the new target. It is updated there.
- Estimate: about 200 lines of code.

## Steps, part 1 (tests first)
1. `packages/chess-core-py/tests/test_item_elo.py`: expected is 0.5 at equal ratings and about 0.85 at 301 points. A solve raises the user and lowers the item by the same step at equal counts. A miss does the reverse. The step shrinks with attempts. K 0 leaves a rating fixed. A sure solve moves little.
2. `item_elo.py`.
3. `ml/tests/test_item_elo_check.py`: on synthetic attempts, the replay equals `learner_models.elo(a, prior, 0.2)` row by row. The match check passes and fails at the tolerances.
4. `item_elo_check.py`, then the run on H1 data.
5. Merge origin/main. Models, migration `items_users_elo`, `sessions/item_rating.py`, the call in `progress.save_attempt`.
6. `api/tests/test_item_rating.py` (Postgres, CI): a solve raises the offset and lowers the item, a miss the reverse. Skips, hinted tries, own-game items, watched examples and second attempts follow the rules above. Two attempts in a row use the stored counts. The schema check on `items.elo`.

## Done means
- `uv run pytest -q packages/chess-core-py/tests/test_item_elo.py ml/tests/test_item_elo_check.py`: pass.
- `uv run --package premove-ml python -m premove_ml.item_elo_check --attempts-dir <H1 data>`: AUC and calibration within tolerance of H1a.
- CI: API tests, migrations with one head, mypy, ruff.

## Not in scope
- Maia-2 priors (H3 part 2). Screen changes: design is on hold. The guest planner. FSRS re-tests (G9).

## Size
- Part 1: about 250 lines of code plus tests. Part 2: about 200. Together over 400, so two PRs.

## Dependencies
- None. numpy and duckdb in ml already.

## Docs
- `docs/product/design-notes.md` (one line), `docs/process/session-log.md` (one line), `ARCHITECTURE.md` (sessions row), `plans/phase-g-h-rows.md` (row G8 state). Part 2 adds the metric query.

## Decisions for Shrish
1. Item step K 0.1 logit. Options: 0.1, 0.2, or 0 (items stay at the puzzle rating). Recommendation: 0.1 until real users give data to tune it.
2. No trial window for the target arms. Recommendation: keep the arm per user while G8 runs, and read the query after 3 weeks.

## Self-review (docs/process/review-checklist.md)
1. Scope: row G8 only. Maia-2 is a seam. Pass.
2. Fixed decisions: Python API, Postgres, no client database access. Pass.
3. Dependencies: none. Pass.
4. License: formulas only. Pass.
5. Security: no new endpoint. `save_attempt` runs behind the existing auth check. No secrets. Pass.
6. Tests: named above, pure tests first. Pass.
7. Done means: each check has a command and a result. Pass.
8. Size: split in two PRs under 400 each. Pass.
9. No speculative code: the seam is one function with one caller. Pass.
10. Plain language, with decisions and recommendations. Pass.
11. Docs: listed. Pass.

## Part 2 build notes (2026-12-17)
- Accepted choices: only the first try counts. No trial window. The update runs in `save_attempt`.
- User rating: `user_rating(game_ratings, offset)` in `difficulty.py`. The median of the newest 20 game ratings, else 1500, plus `users.elo_offset`. It replaces `rating_estimate`, its K 32 window and `PlannerInput.attempts`. The offset now learns what that window learned.
- Item rating: the pool query reads `items.elo` per puzzle as `PuzzleRow.elo`. `PuzzleRow.strength` is `elo`, else the puzzle rating.
- `pick_puzzle(pool, user, target, ...)` keeps the 100, 200 and 400 windows on strength. It ranks by the distance of predicted success from the target's success, then puzzle id. The seeded pick among the closest 5 stays.
- `PlannerInput.success` holds the arm. `targets(user, success)` gives the core rating. Card sessions use the same arm.
- `rate_attempt` returns the predicted success before the update, or None when nothing is rated. `save_attempt` logs `success_target` in daily sessions with day, arm (70, 80 or 90), chance and solved.
- Golden session: the fixture drops `attempts` and adds `elo_offset` 34 and `success` 0.8. One puzzle gets a stored `elo`. The expected session is regenerated and hand-checked in the test comment.
- Tests first: `test_success_target.py` (arm and props), `test_session_difficulty.py` (user rating, pick by predicted success, stored elo), `test_session_compose.py` (arm moves the core puzzle). Postgres tests in CI: pool reads `items.elo`, inputs carry offset and arm, the route writes one event.

## Part 2 self-review (docs/process/review-checklist.md)
1. Scope: G8 part 2 only. No screen change. The guest planner and Maia-2 priors stay out. Pass.
2. Fixed decisions: Python API and Postgres. No client database access. Pass.
3. Dependencies: none. `hashlib` is standard library. Pass.
4. License: formulas only. Pass.
5. Security: no new endpoint. The attempts route keeps its auth check. No secrets. Pass.
6. Tests: named above. Pure tests come first. Pass.
7. Done means: pure tests and ruff, mypy locally. Postgres tests and the golden session in CI. Pass.
8. Size: about 200 lines of code, plus tests. Under 400. Pass.
9. No speculative code: one arm function, one props function, one event. Pass.
10. Plain language. The open choices were accepted as recommended. Pass.
11. Docs: growth doc metric query, `design-notes.md`, `session-log.md`, row G8. No migration and no schema change, so no API client change. Pass.
