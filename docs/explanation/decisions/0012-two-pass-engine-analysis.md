---
status: accepted
date: 2026-10-22
decision-makers: Shrish
---

# Analyze in two passes: 10,000 nodes, then 50,000 on flagged moves

## Context and problem statement

ADR 0011 set 50,000 nodes per search. On the phone, a user with no Lichess analysis needs about 1,400 engine moves. The one-pass pool then took 62 s to the partial report and 148 s in total (C4b reference). The budget is 60 s for the partial report and 150 s for all games.

C4b measured two-pass analysis in `/lab`, but only as a projection from separate runs. This record adopts it in the engine pool and measures the real pool end to end.

## Considered options

1. One pass at 50,000 nodes (ADR 0011).
2. Two-pass with a 5,000 node shallow pass, thresholds 1, 2, 3 or 5 points.
3. Two-pass with a 10,000 node shallow pass, thresholds 1, 2, 3 or 5 points.

## Decision outcome

Chosen option: two-pass with a 10,000 node shallow pass and a threshold of 1 point. The reasons:

- C4b on the phone: recall blunder 99.0 %, mistake 96.8 %, inaccuracy 93.8 %. This meets the bar (98, 95 and 90 %) with the most margin.
- No 5,000 node row met the recall bar on the phone.
- The real pool meets the time budget on the phone (table below).

### How it works

- Each engine move first gets the searches of ADR 0011 at 10,000 nodes. That is MultiPV 2 before the move. A played move outside the 2 lines also gets MultiPV 1 after it.
- The pool computes the drop in the mover's win chance from these evals (`moverDrop` in `@premove/chess-core`).
- A drop of 1 point or more flags the move. The same worker then runs the searches again at 50,000 nodes and keeps those evals. Unflagged moves keep the shallow evals.
- The two passes run per move, so games finish in job order and the partial report works as before.
- The engine hash carries over from the shallow search to the full search. C4b measured with the same warm hash.

### Where the setting lives

- `TWO_PASS` in `web/lib/engine/pool.ts`. The full limit is the caller's `limit` (50,000 nodes).
- A change to the shallow limit or the threshold needs a new measurement like C4b: recall against a one-pass reference and the phone time. A code edit alone is not enough.

### Phone

Samsung Galaxy F55 5G, Android, 8 cores, Chrome 155, 4 workers. `thibault`, Lichess evals ignored, 50 games, 1,408 engine moves, 0 failed. One run on a cool phone. Times start at Analyze.

| Run | Partial | Total | Flagged | Source |
|---|---|---|---|---|
| One pass, 50,000 nodes | 61.6 s | 148.2 s | 100 % | C4b reference, 1,402 moves |
| Two-pass, projected | 46.5 s | 107.4 s | 38.4 % | C4b projection, 1,402 moves |
| Two-pass, real pool | 43.7 s | 108.3 s | 38.3 % | This session, 1,408 moves |

- The real pool meets the budget: 43.7 s to the partial report (60 s target) and 108.3 s in total (150 s budget).
- The C4b projection was close: 3 s slower than projected for the partial report, 1 s faster in total.
- The first 20 games had 42.2 % flagged moves, against 38.3 % for all games. Flagged moves cluster a little in the early games, but the partial report still has 16 s of margin.
- Engine load: 0.5 s. Shallow engine time: 130 s, summed over the 4 workers.
- The games fetch took 9.6 s in this run, against 3 to 4 s in earlier runs. The visitor's wait from Fetch to the partial report was about 54 s. The 60 s target counts from Analyze, not from Fetch. A slow fetch uses most of the margin.
- The export now gives 1,408 engine moves, against 1,402 in C4b. `thibault`'s last 50 games changed slightly.

### Laptop

4 cores, Chrome headless through Playwright, same user and settings. 0 failed moves. Another process kept the CPU at about 82 %, so these times are a note only.

| Run | Partial | Total | Flagged |
|---|---|---|---|
| Two-pass, real pool | 148.7 s | 224.2 s | 38.6 % |

The C4b laptop reference (118 s and 253 s) ran with less load. The two laptop runs cannot be compared.

### Consequences

- Good: the phone meets the time budget with recall from C4b above the bar.
- Bad: unflagged moves keep 10,000 node evals and lines. They are not good enough for the criticality tag. See "Follow-up (C5)".
- Bad: error recall comes from C4b, not from this run. The pool code reuses the same win-chance math, and unit tests cover the flag logic.
- `/lab` keeps a "Two-pass" box. Unticked, it runs one pass for a comparison on the same device. The C4b experiment is in commit 2fedbee.

## Follow-up (C5): shallow lines and criticality

C5 checked the criticality tag (`criticality` in `@premove/chess-core`) on unflagged moves. These moves keep their 10,000 node lines. The reference is a one-pass run at 50,000 nodes on the same moves.

Laptop, Chrome headless through Playwright, `thibault`, Lichess evals ignored, 1,408 engine moves. A node-limited search on one thread gives the same lines on any device, so the busy laptop does not change the result. The two-pass run kept 858 moves at the shallow pass.

| Measure | Value | Bar |
|---|---|---|
| Moves compared | 858 | |
| Reference critical moves | 139 | 20 or more, so not low confidence |
| Critical precision | 88.6 % | 90 % |
| Critical recall | 84.2 % | 90 % |
| All four labels agree | 76.1 % | |

Counts, full-line label (rows) against shallow-line label (columns):

| Full \ Shallow | critical | normal | flexible | forced |
|---|---|---|---|---|
| critical | 117 | 21 | 1 | 0 |
| normal | 15 | 131 | 92 | 0 |
| flexible | 0 | 76 | 386 | 0 |
| forced | 0 | 0 | 0 | 19 |

- The bar fails. Shallow lines miss 22 of 139 critical moves and add 15 false ones.
- The flexible edge (gap under 2 points) is noisier still: flexible precision 80.8 %, recall 83.5 %. This affects `slow-flexible`.
- The two runs had different engine hash states. Part of the disagreement can be hash noise, not depth. This run does not measure that noise.
- No threshold was tuned (plan decision).
- Options for C6: a full search on unflagged moves whose shallow gap is near a threshold, or report criticality only from moves with full lines. Each option needs a time measurement like C4b.
- Run: `LAB_BENCH=1 LAB_COMPARE=1 LAB_USER=thibault LAB_IGNORE_LICHESS=1 npx playwright test lab-run` in `web/`. It writes `test-results/lab-critical.json`.

## More information

- Plan: `plans/start-phase-c-session-jazzy-gadget.md`
- [ADR 0011](0011-stockfish-lite-single-engine.md), "Follow-up (C4b)": the experiment tables.
- Run: `LAB_BENCH=1 LAB_USER=thibault LAB_IGNORE_LICHESS=1 npx playwright test lab-run` in `web/`.
