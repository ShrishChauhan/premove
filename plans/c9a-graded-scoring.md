# Plan: c9 PR A, graded scoring for flexible positions

- Status: gate passed 2026-12-17 (57%). Built. PR open, waits for review.
- Source: `plans/research-c9-lesson-structures.md`, PR A, "Two lesson shapes" and "Item mix".
- Branch: `feat/graded-scoring` from main.

## Goal
- Quiet positions often have several good moves. The grade should say how close a move came, not only right or wrong.
- Offline gate first. Build only if the gate passes.
- Done means: the gate number is recorded. On a pass, a graded score is stored behind a server flag. With the flag off, every rule stays as it is.

## What exists (read before planning)
- Own-game judge, `web/lib/session/judge.ts` `isOwnGameCorrect`: the stored solution is right. Any other move is right when it loses under `INACCURACY_DROP` (5 points) of win chance against the engine's best line.
- So today's own-game grade already accepts every move within 5 points. A good second move is never marked wrong. The research plan assumed otherwise.
- `attempts.correct` means a first try with no wrong move, no hint and no skip.
- G8 (`sessions/item_rating.py`): `item_prior` is None for own-game items, so own-game attempts move no rating. Only puzzles are rated.
- G9 (`sessions/retests.py` `grade`): a miss is Again. A solve is Easy, Good or Hard by think time. It applies to any item with detector themes.
- Puzzles keep exact answers (`isPuzzleMoveCorrect`). This plan does not touch them.

## Offline gate (fixed before the run)
- Script: `ml/src/premove_ml/flex_audit.py`. It reuses the G6 outpost audit sample (`_load`), depth 12 and 2 workers.
- Quiet own-game item, the G6 audits' quiet on the product's own-game pool:
  1. The played move is an inaccuracy or worse (drop of 5 points or more). This is the `anything_here` pool.
  2. `no_board_story` (G6c): no ending, nothing loose, the played move drops nothing.
  3. The engine's best line has no capture, check or promotion in its first 4 plies (G6 `_quiet`).
- One item per game. Dump month 2026-11, rapid, ply 16 or later, game hash bucket 20 (G6 used 6 to 10).
- Product engine: Stockfish 19 lite single in Node. MultiPV 3, depth 12.
- Measure: the share of items where line 2 is within 2 win-chance points of line 1.
- Gate: 30% or more passes. Also printed for context: the share within 5 points.

## Gate result (2026-12-17)
- 21,666 candidates in bucket 20. The first 200 with a quiet best line were read.
- Second move within 2 points: 57.0% (114 of 200). Gate 30%: pass.
- Within 1 point: 38%. Within 3: 69.5%. Within 5: 86.5%. Lines 2 and 3 both within 2: 30%.
- Median mover rating 1524, median drop of the played move 9.6 points.
- So most quiet items have a near equal second move. Today's judge already accepts it as right. The score adds how close it came.

## Score rule (on a pass)
- `ownGameScore(drop)`: 1 for a drop of 2 points or less, 0 at 5 or more, linear between. The stored solution scores 1.
- The score refines today's grade. A first unaided move that the judge accepts scores above 0. So `correct` keeps its exact meaning.

## How the score maps to existing fields (decision 1)
- `correct`: unchanged. A move within 5 points stays right. Making `correct` need full credit would mark 2 to 5 point moves wrong. That is stricter than today, the opposite of the research plan's aim.
- `attempts.score`: new nullable real column. Stored only with the flag on, on own-game items, for a first unaided solve. Else NULL. A wrong, hinted or skipped try has no score.
- G8 ratings: no change. Own-game items have no prior, so they are not rated. When H3 adds a Maia-2 prior, the score becomes the outcome there. That is a later row.
- G9 grades: a solve with a score under 1 grades Hard, whatever the time. A near move passes but comes back sooner. With the flag off the score is NULL and the rule is unchanged.

## Flag
- Setting `graded_scoring_enabled: bool = False`. `.env.example` sets it true, like G13's `loss_review_enabled`.
- The browser always sends `score` on own-game items. The server stores it only with the flag on and an own-game item. Off, the field is ignored.
- No UI change in this PR. The web cannot read the flag yet. A "Good move, best was X" line needs the flag in the today response. Decision 2.

## Changes
1. Tests first, pure: `ml/tests/test_flex_audit.py`, `web/lib/session/judge.test.ts` (score bands, solution, black to move), `web/lib/session/player.test.ts` (score on a near move, none after a wrong try or a hint), `api/tests/test_retests.py` (Hard for a partial score, unchanged without one).
2. DB tests, run in CI (no Docker locally): `api/tests/test_session_progress.py` (score stored with the flag on for an own-game item, NULL for a puzzle and with the flag off, bad scores are 422). `api/tests/test_schema_training.py` (the two checks). `web/e2e/session.spec.ts` expects `score` on the own-game solve.
3. Migration, single head: `attempts.score real NULL`. Checks: `score BETWEEN 0 AND 1`, and a score needs `correct`.
4. `AttemptBody.score: float | None` (0 to 1). A score needs `correct`.
5. `save_attempt(..., graded=False)`: stores the score per the rule. `record_try` takes the stored score.
6. `retests.grade(correct, time_ms, solution, score=None)`.
7. Router passes `settings.graded_scoring_enabled`.
8. Web: `ownGameScore` in `judge.ts`. The player keeps the drop of the solving move and `attemptResult` sends `score` in own mode.
9. Regenerate the API client.
10. Docs: `docs/reference/schema-v1.md` (the column), `ARCHITECTURE.md` (sessions row), `docs/product/design-notes.md` and `docs/process/session-log.md` (one dated line each).

## Checks
- `uv run ruff format --check`, `uv run ruff check`, `uv run mypy api`, then `uv run mypy ml/src ml/tests packages/chess-core-py`.
- `uv run pytest -q` on the pure tests named above.
- Web: `npm run typecheck`, `lint`, `format:check`, `vitest --pool=threads --maxWorkers=1` on the touched files.
- `uv run alembic heads`: one head. CI runs the migration round trip and DB tests.

## Size
- About 250 changed code lines plus the generated client. Under the 400 line limit.

## Decisions for Shrish
1. `correct` stays as today's 5-point rule. The score adds detail under it. Recommended. Option B: `correct` only at full credit. It marks more moves wrong than today.
2. The "best was X" feedback waits for a follow-up that sends the flag to the web. Recommended: build it with PR B's hint ladder, which touches the same player.

## Risks
- The browser computes the score, as it computes `correct`. A tampered client can send any score. Same trust as today.
- Partial credit could hide a weakness. The 5-point cap and the Hard grade keep near moves visible.

## Self-review (docs/process/review-checklist.md)
1. Scope: PR A only. PR B to E untouched. Pass.
2. Fixed decisions: the engine decides the score. No LLM. Pass.
3. Dependencies: none. Pass.
4. License: no copied code. Pass.
5. Security: no new endpoint. The attempts route already checks auth and ownership. Pass.
6. Tests: named above, written first. Pass.
7. Done means: the gate number and the checks above. Pass.
8. Size: about 250 lines. Pass.
9. No speculative code: G8 gets no change until it has an own-game prior. Pass.
10. Plain language: pass. Decisions have a recommendation.
11. Docs: named in step 10. Pass.

## New dependencies, services or top-level folders
- None
