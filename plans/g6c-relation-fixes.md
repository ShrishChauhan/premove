# Plan: G6c relation fact fixes from the G6b reads

- Status: built 2026-12-14, gate fail on untagged pin. Self-reviewed. Build thread, no Cowork step.
- Source: `plans/g6b-puzzle-themes.md`, "Fix list per fact".
- Branch `feat/relation-fixes`.
- Problem: G6b read 300 disagreements with puzzle themes. Most misses blame our facts. The worst cause is `threatened`. It returns nothing when the side to move is in check. So checking forks and discovered attacks on loose pieces go unseen. The coach states these facts in the product.

## Fixes to the facts (both ports, highest impact first)
1. `threatened` in check. The side in check must answer the check first. A piece counts when the other side still wins it after every legal reply. The gain is the smallest over the replies. Checkmate gives no threatened pieces. This reaches `forks`, `discovered`, `new_attacks` and `saved`.
2. Forks that win nothing. Drop a fork when the forked side is to move and can take the forker for free or for an even trade. "Even trade" means the capture loses no material after SEE.
3. Skewers that win nothing:
   - The piece behind must be a knight, bishop, rook or queen.
   - The slider must win it once the front piece moves. That holds when it has no defender besides the front piece, or when it is worth more than the slider.
   - Drop a skewer when the skewered side is to move and can take the slider for free or for an even trade.
   - Drop every skewer on a checkmate board.
4. Pins of a pawn. A pawn counts as pinned only to its king. A pawn pinned to a piece wins nothing in 21 of 25 G6b extras.

## Fixes to the checker map (G6b script only)
5. Overloaded: drop the map from deflection and capturing the defender. Overloaded leaves the agreement table, because no theme names it. The sample strata keep the G6b kinds, so the 2,000 puzzles stay the same.
6. Discovered: add the discoveredCheck theme.
7. Pin scope: the checker also fires pin when the move uses a pin that exists before it. The move takes the pinned piece, attacks it, or lands on a square the pinned piece guards off its line.

## Not in this plan
- Skewer fix 3 (equal-value front piece). An equal front piece can take the slider back along the line. Fix 2 drops that case again. Two misses only.
- Discovered fixes 2 and 3 (pawn targets with check, mutual attacks). Fork fix 1 covers 18 of 25 misses first.
- Pins that hold nothing beyond pawn pins. No clear rule yet.
- Hanging recaptures. Hanging is not in the gate.

## Product facts that change
- `fork`, `discovered` and `attacks` now fire for checking moves onto loose pieces.
- `fork` drops forks whose forker is lost at once.
- `skewer` drops skewers of a pawn or a defended cheap piece, skewers by a lost slider, and skewers on mate.
- `pin` drops pawns pinned to a piece.
- The coach cache key holds the fact texts, so new facts get new keys. No version bump.

## Build
1. Tests first.
   - Shared fixtures: new cases in `packages/chess-core/fixtures/relations.json`. Check fork, check fork the reply saves, forker taken, skewer of a pawn, skewer of a defended rook, skewer by a lost slider, skewer on mate, pawn pinned to a rook. A scratch script rewrites the expected outputs from the Python port. Then each new case is checked by hand.
   - `test_relations.py`: `threatened` in check, the claim 5 test updated.
   - `test_puzzle_theme_check.py`: the new map, a checking fork fires fork, a used pin fires pin.
2. Python: `relations.py` (threatened, forks, skewers, pins).
3. TypeScript: the same four functions in `relations.ts`. Both ports pass the shared file.
4. Checker: `puzzle_theme_check.py` map and the used-pin rule.
5. Rerun the G6b check on the same sample, seed 7. Report before and after against the unchanged gate.

## Gate (G6b, unchanged)
- Fork, pin and skewer facts agree with their theme on 80% or more of tagged puzzles, any solver move.
- They fire on 10% or less of untagged puzzles.
- The G6b read verdicts are gone with the G6b worktree. This rerun reports agreement only. A new read waits for a pass on rates.

## Files
- `packages/chess-core-py/src/premove_chess/relations.py`, `packages/chess-core/src/relations.ts`.
- `packages/chess-core/fixtures/relations.json`, `packages/chess-core-py/tests/test_relations.py`.
- Test positions that held a skewer that wins nothing: `test_coach_facts.py`, `ml/tests/test_coach_agreement.py`.
- `ml/src/premove_ml/puzzle_theme_check.py`, `ml/tests/test_puzzle_theme_check.py`.
- Docs: `ml/model-cards/coach-eval.md` ("Puzzle themes (G6b)"), `plans/research-queue.md`, `docs/product/design-notes.md`, `docs/process/session-log.md`.

## Checks
- `uv run ruff format`, `uv run ruff check`, `uv run mypy ml/src ml/tests packages/chess-core-py`: clean.
- pytest for `packages/chess-core-py/tests` and `ml/tests`, `-p no:cacheprovider`, `--basetemp` in the worktree: all pass.
- In `packages/chess-core`: `npx vitest run`, `npm run typecheck`, `npm run lint`, `npm run format:check`: clean.
- Pure API coach tests that read the facts: pass.
- The check rerun writes `ml/data/puzzle-themes-v1/agreement.json`. Target: under 10 minutes.

## Size
About 150 changed lines of code, 60 of tests, plus fixture JSON.

## Self-review (docs/process/review-checklist.md)
1. Scope: the G6b fix list items the reads blame on our facts, plus the listed map fixes. No new fact kind. Pass.
2. Fixed decisions: the engine stays the source of truth. These facts are rules with no engine. Both ports stay in step. Pass.
3. Dependencies: none. Pass.
4. License: no Lichess code read or copied. The themes come from the CC0 data file. Pass.
5. Security: no endpoint, no secret. Pass.
6. Tests: named in build step 1, written before the code. Pass.
7. Done means: each check has a command and a target. Pass.
8. Size: under 400 lines of code and tests. Fixture JSON is data. Pass.
9. No speculative code: each rule answers a counted G6b cause. Pass.
10. Plain language: each rule is one or two sentences. Pass.
11. Docs: named above. Pass.
- Risk: the checker's used-pin rule widens what counts as a pin. It may raise the untagged pin rate. The rule is fixed before the rerun and is not tuned after it.

## Decisions for Shrish
- None before the build. The fix list is approved under the autonomy grant.

## Changes during the build
- The G6b worktree and its verdict file were gone. A rerun of the old code on main gave the same G6b rates. It served as the "before".
- `cheaper-behind` and the coach skewer test changed. The knight behind is guarded by its king, and the queen took the bishop for free. Both were skewers that win nothing. The coach and agreement tests give the bishop a rook guard.
- `skewer-king`: the a8 queen is now threatened. The king in check cannot save it.

## Result (2026-12-14)
- Tagged, any move: fork 82.6% (was 57.5%), pin 94.2% (was 64.6%), skewer 91.5% (was 97.7%), discovered 79.0% (was 48.7%).
- Untagged, any move: fork 5.1% (was 6.6%), pin 27.0% (was 24.9%), skewer 2.7% (was 15.1%), discovered 2.1% (was 2.1%).
- Gate: fail on pin untagged only. Fork and skewer pass.
- The created-pin fact alone: 56.7% tagged, 11.8% untagged. The checker's used-pin rule adds the rest of both. It was fixed before the run and stays as it is.
- Details: `ml/model-cards/coach-eval.md`, "Rerun after the G6c fixes".

## Decisions for Shrish (after the build)
- Pin needs a choice before a second rerun. Option A: a coach fact for used pins, then a read of the untagged hits. Option B: score pin on created pins only and fix the 11.8% with a "holds nothing" rule. Recommendation: B. It keeps the checker equal to what the coach says.
