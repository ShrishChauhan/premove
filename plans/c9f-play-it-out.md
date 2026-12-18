# Plan: c9 shape E, play it out against Maia-2 at rating +200 (offline gate)

- Status: planned 2026-12-18. Offline gate only. Gate and sample fixed before the run. Self-reviewed. Build thread, no Cowork step.
- Source: PR E in `plans/research-c9-lesson-structures.md` (coach method T4).
- Branch `feat/play-it-out` from main.
- Read first: `plans/h3-maia-browser.md`, `ml/model-cards/maia-onnx.md`, `premove_ml/slide_audit.py`, `premove_ml/two_futures_audit.py`, `premove_ml/human_optimal.py` (`open_maia`).
- Out of bounds: the coach path (`premove_chess.coach_*`, `coach_eval.py`, `coach_claims.py`, the coach endpoint). A coach eval rerun is in progress.

## Idea
- From a slide's start, the user plays 8 moves against Maia-2 set 200 points above their rating.
- One Stockfish eval at the start and one at the end score the result as a win-chance change.
- The item only teaches if Maia-2 at +200 punishes a slow drift. A partner that gives the edge back teaches nothing.

## The gate question
- Does Maia-2 at +200 win ground from a user-level player in these quiet positions?
- Does it still let a strong player hold? A task that best play cannot hold is unfair.

## Offline gate (fixed before the run)
- Starts: 50 slide starts, 25 per band (1200, 1600). One slide per game, the `slide_audit` rules.
- Fresh sample: dump positions v2, 2026-11, rapid, bucket 17, seed 17. Buckets 6 to 15 and 20 went to earlier rounds.
- The user's rating R is the band floor: 1200 or 1600. The partner plays at R + 200. The 1600 band is the research plan's exact setting.
- Three arms per start. Each plays 16 plies (8 moves per side), or stops when the game ends.
  1. User: Maia-2 at R plays the mover. Maia-2 at R + 200 plays the partner.
  2. Swap: the same start with the ratings swapped. This controls for drift built into the start.
  3. Best: Stockfish best move (depth 12) plays the mover. Maia-2 at R + 200 plays the partner.
- Maia-2 moves are sampled from its move odds, as a person would play. Each playout seeds its own sampler from the game id and arm.
- Score: the mover's win chance at depth 12 at the start and at the end. A mate scores 0 or 100, a draw 50.
- Strong side gain: the R + 200 side's win-chance gain from start to end. The user arm gives the partner's gain, the swap arm the mover's gain.
- Gate (the research plan's number): the mean strong side gain over the 100 user and swap playouts is 5 points or more.
- Beatable check (added here, set before the run): in the best arm, the mover's mean change is -2 points or better. Best play must hold against the partner.
- The gate passes when both hold.
- Reported, not gated:
  - The user arm alone: the partner's mean gain, per band, and the share of playouts where it gains 5 points or more.
  - Realism: Maia-2 top-1 against the move played in the source game, at the players' own ratings. All plies of each slide stretch, with a 95% Wilson interval.
  - Six example playouts in SAN, for the PR and the result section.
- No board read. The research plan sets a number gate for PR E.
- Pass: plan the session step (the play-out item) as the next PR. No UI here.
- Fail: record miss reasons here. Recommend a next step.

## Where it runs
- Maia-2 needs torch. The laptop has under 1 GB free, so the playouts run on Kaggle.
- The laptop builds the starts with DuckDB (`--build`). They go up as a private dataset, as for the concept job.
- Kaggle job `playout`: kernel `premove-play-it-out`, dataset `premove-play-it-out-v1`, maia2 0.11.0 with `--no-deps` as in H4, apt Stockfish. Under 15 minutes.
- Laptop check first: `--fake-maia --limit 2` with the product engine in Node, 1 worker.

## Files
- `ml/src/premove_ml/playout_audit.py` (new): `build_starts`, `sample_move`, `playout`, `summarize`, `gate`, `run`, `main`, `log_manifest`.
- `ml/tests/test_playout_audit.py` (new), tests first:
  - `sample_move` follows the odds on a seeded sampler and returns the only move of a one-move position.
  - `playout` gives each side the right rating, stops at 16 plies, and stops at mate.
  - `real_plies` reads the slide stretch with both players' ratings.
  - `summarize` and `gate`: strong side gain per arm, pass at 5.0, fail at 4.9, the beatable bar at -2.
- `ml/src/premove_ml/kaggle_run.py`: the `playout` job and its `data` upload. A test in `test_kaggle_run.py`.

## Steps
1. Tests, then `playout_audit.py`.
2. The `kaggle_run` job and its test.
3. Checks, commit. Laptop `--fake-maia --limit 2`.
4. `--build`, `kaggle_run data --job playout`, `push`, `status`, `fetch`.
5. Result section, docs, PR.

## Done means
- `uv run pytest ml/tests/test_playout_audit.py ml/tests/test_kaggle_run.py -q -p no:cacheprovider`: pass.
- `uv run ruff format --check`, `ruff check`, `mypy ml/src ml/tests packages/chess-core-py`: clean.
- The gate numbers and the examples sit in this plan.

## Size
- Module about 220 lines, tests about 120, `kaggle_run` about 20. Under 400.

## Dependencies
- None new. maia2 0.11.0 (MIT) stays Kaggle only, as in H4 and H3.

## Docs
- This plan. One dated line each in `docs/product/design-notes.md` and `docs/process/session-log.md`. One result line in `plans/research-c9-lesson-structures.md`.
- HANDOFF.md and `plans/research-queue.md` stay untouched.

## Self-review (docs/process/review-checklist.md)
1. Scope: the PR E offline gate only. No session step, no UI. Pass.
2. Fixed decisions: the engine scores, Maia-2 only plays. No LLM. Pass.
3. Dependencies: none new. Pass.
4. Licence: Maia-2 MIT. Stockfish runs as a separate binary on Kaggle. Pass.
5. Security: no endpoint, no secrets. The kaggle CLI reads its own token. Pass.
6. Tests: named above, written first. Pass.
7. Done means: commands and expected results above. Pass.
8. Size: about 360 lines. Pass.
9. No speculative code: the module serves this gate only. Pass.
10. Plain language: pass. No decision for Shrish before the run.
11. Docs: named above. Pass.

## Risks
- Depth 12 evals disagree between runs. 100 playouts average that out.
- Starts sit between 20 and 80. Swings near 50 move win chance the most.
- Sampled moves make each playout one draw. The swap arm and the means carry the gate.
