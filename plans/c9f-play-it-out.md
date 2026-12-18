# Plan: c9 shape E, play it out against Maia-2 at rating +200 (offline gate)

- Status: round 1 built 2026-12-18, gate fail at 3.8 points (bar 5). Round 2 built 2026-12-18, gate pass at 14.6 points with the partner on Maia-2's top move. Offline gate only. Gates and samples fixed before each run. Self-reviewed. Build thread, no Cowork step.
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

## Result (2026-12-18)
- Kaggle kernel `premove-play-it-out` version 1, code commit be90589. 50 starts, 25 per band, 150 playouts.
- Laptop: 50 of 51 slide games at 1200 and 50 of 92 at 1600 in bucket 17.
- Gate: fail.

| Measure | Value | Bar | Call |
|---|---|---|---|
| R + 200 side gain, user and swap arms (100 playouts) | 3.76 points | 5 or more | fail |
| Same, paired per start: standard error | 2.4 points | | |
| Mover change with Stockfish against R + 200 (best arm) | +26.9 points | -2 or better | pass |
| Best arm starts that hold to -2 | 49 of 50 | | |

- Reported, not gated:
  - User arm alone: the partner gains 0.7 points on average. 2.5 at 1200 and -1.1 at 1600, in points. It gains 5 or more in 21 of 50 playouts and loses 5 or more in 16.
  - Paired gain by band: 5.4 points at 1200 and 2.1 points at 1600. The research plan's own setting (1600 against 1800) is the weaker one.
  - Swings: 17 of 50 user playouts and 18 of 50 swap playouts move 20 points or more. The playout spread is 24 points.
  - Realism: Maia-2 top-1 matches the source game's move on 52.7% of 554 plies (95% interval 48.6 to 56.8%).
  - Games over inside 16 plies: 0 user, 2 swap, 4 best.

### Examples
- `cXUTLSel` (1200, move 2): the user side plays 2. Qe2 and 3. Qd3, drops e4, and the partner forks with ...Nc3+ for a change of -45.6 points. A tactic decides it, not a slow squeeze.
- `kV0OLZDS` (1200, move 10, Black): the 1400 partner lets ...Qxb2 and ...Qxc3 take two pawns. The user side gains 35.7 points. The stronger partner gives the edge back.
- `Mhk2xlv3` (1600, move 22, Black): the user arm drops material after 22...Re2+ 23. Rd2 Ra2 24. Rxe2, a change of -51.4 points. The swap arm wins the b2 bishop with ...Rb4+, a change of +38.9 points. Same start, opposite result, both from one tactic.
- `vcTnvnKc` (1600, move 5): an even open centre after 5. d4 d5 gives +4.6 points. It is the only quiet playout of the six.
- `MUNX1EyE` (1600, move 26): every arm ends at 100. Depth 12 scored the start at 31.3 points and missed the mating net after Qe7. A start eval can be wrong by a whole result.
- `gMO7Df5q` (1600, move 16): the one best-arm playout under -2 points. Stockfish keeps a closed position and the partner holds.

### Miss reasons
1. Tactics decide the playouts. A third swing 20 points or more. Sampled Maia-2 moves at 1200 to 1800 drop material on both sides. A quiet start does not stay quiet for 8 moves.
2. 200 points is a small gap for Maia-2. The paired gain is 3.8 points, with a 95% interval of about -1 to 8.5 points. At 1600 it is 2.1 points.
3. The partner gives edges back. In the user arm alone it gains 0.7 on average, and loses 5 or more in 16 of 50 playouts.
4. Not a reason: the partner is beatable. Best play gains 27 points against it.

### Recommendation
- Do not plan the play-it-out session step yet.
- Round 2, same gate, fresh bucket 18: the partner plays Maia-2's top move at R + 200 instead of a sampled one. The user side stays sampled. This removes most partner blunders and keeps human-like choices.
- If round 2 fails, score the user's playout against the best arm's result (a graded play-out), not against the start. The partner then only needs to be realistic, which it is at 52.7% top-1.
- 1200 users pass on their own, at 5.4 points. A 1200-only item is a fallback. It needs a larger sample to confirm.

## Risks
- Depth 12 evals disagree between runs. 100 playouts average that out.
- Starts sit between 20 and 80. Swings near 50 move win chance the most.
- Sampled moves make each playout one draw. The swap arm and the means carry the gate.

## Round 2 (fixed before the run, 2026-12-18)
- Branch `feat/play-it-out-r2` from main. Output `playout-v2`.
- Fresh sample: dump positions v2, 2026-11, rapid, bucket 18, seed 18. Same 50 starts design, 25 per band.
- One change: the R + 200 side plays Maia-2's top move in every arm. A tie goes to the first move in UCI order. The R side still samples.
- Same three arms, same plies, same depth 12 score. Same bars: strong side gain 5 or more, best arm -2 or better.
- Reported, not gated:
  - Graded score, round 1's recommendation: the user arm's end minus the best arm's end, all and per band.
  - The paired standard error of the strong side gain, for the sample size of a follow-up.
  - The round 1 reported numbers, again.
- Pass: plan the play-out session step as the next PR. No UI.
- Fail: recommend between (a) the graded score and (b) a 1200-only item, with the sample size to confirm it.
- Tests first: `maia_top` picks the top move and breaks ties by UCI. The strong side plays the top move in all three arms. `summarize` reports the graded score and the standard error.

## Round 2 result (2026-12-18)
- Kaggle kernel `premove-play-it-out` version 2, code commit 074e8fd. 50 starts, 25 per band, 150 playouts.
- Laptop: 50 of 61 slide games at 1200 and 50 of 93 at 1600 in bucket 18.
- Gate: pass.

| Measure | Round 2 | Round 1 | Bar | Call |
|---|---|---|---|---|
| R + 200 side gain, user and swap arms (100 playouts) | 14.61 points | 3.76 | 5 or more | pass |
| Same, paired per start: standard error | 1.72 points | 2.4 | | |
| Mover change with Stockfish against R + 200 (best arm) | +24.2 points | +26.9 | -2 or better | pass |
| Best arm starts that hold to -2 | 50 of 50 | 49 of 50 | | |

- Reported, not gated:
  - Paired gain by band: 14.7 points at 1200 and 14.5 at 1600. Both bands pass alone.
  - User arm alone: the partner gains 13.9 points on average, 11.7 at 1200 and 16.2 at 1600. It gains 5 or more in 37 of 50 playouts and loses 5 or more in 9.
  - Graded score: the user arm ends 38.2 points below the best arm. 35.7 at 1200 and 40.6 at 1600. The user arm matches or beats the best arm in 5 of 50.
  - Swings: 20 of 50 user playouts and 25 of 50 swap playouts still move 20 points or more. The playout spread is 21 points.
  - Realism: Maia-2 top-1 matches the source game's move on 52.0% of 508 plies (95% interval 47.6 to 56.3%).
  - Games over inside 16 plies: 0 user, 3 swap, 1 best.

### Examples
- `PdfkqEVl` (1200, move 17): the user side lets ...Nxg3 and ...Bxg3 open the king. The partner mates with 24. Qxh7#. A change of -58.5 points.
- `P8b9rZF6` (1600, move 10): after the queen trade the partner wins a piece with 17. Rxd7. A change of -57.4 points.
- `HXNTuBCe` (1600, move 8): 11...Bxf3 12. gxf3 gives up the bishop pair and the pawn shape. A slow loss of 14.1 points, the target case.
- `kar7MmlF` (1200, move 5): 8...Nc8 and 9. Bxf5 exf5 leave Black passive. A slow loss of 12.8 points.
- `1MmVxKs3` (1200, move 20): the user side wins a pawn and a piece on the queenside for +46.0 points. The top-move partner can still be beaten.

### Read of the result
1. The top-move partner stops giving edges back. Partner losses of 5 or more drop from 16 to 9 of 50.
2. Tactics still decide many playouts. The sampled user side drops material, as a real 1200 player would.
3. Confound: the strong side differs in rating and in policy (top move against a sampled one). The gate tests the item as built, not the 200 points alone.
4. A top-move partner is fixed for a given position. The user's own moves vary, so a repeat is a new game.

### Next step: the play-out session step (next PR, plan only)
- Branch `feat/play-it-out-item` from main. Desktop first. Phones wait for the H3 device gate.
- Source: the c8 slide start already chosen by `sessions.slide_items`. One item per session at most, behind a flag and an arm.
- Partner: Maia-2 ONNX in the browser at R + 200, top move. R is the user's rating band floor.
- Score: Stockfish in the browser scores the start and the end. Report the change, and the best line's end as the graded reference.
- No UI copy decisions in that plan. The engine supplies the numbers.

## Round 2 self-review (docs/process/review-checklist.md)
1. Scope: the round 2 gate only. No session step, no UI. Pass.
2. Fixed decisions: the engine scores, Maia-2 only plays. No LLM. Pass.
3. Dependencies: none new. Pass.
4. Licence: Maia-2 MIT. Stockfish runs as a separate binary on Kaggle. Pass.
5. Security: no endpoint, no secrets. Pass.
6. Tests: `maia_top`, the strong side's top move in all arms, the graded score. Written first. Pass.
7. Done means: pytest, ruff, mypy as in round 1. Pass.
8. Size: about 250 changed lines. Pass.
9. No speculative code: `maia_top` and the graded score serve this gate. Pass.
10. Plain language: pass. No decision for Shrish.
11. Docs: this plan, the research plan line, design notes, session log. Pass.
