# Research plan: combiner v2, an engine-distilled additive concept model (cycle 11)

- Status: approved (research loop, 2026-12-18). Shrish's goal (2026-12-17): coach v3 runs detectors, then a combiner, then a writer, and beats both current coaches.
- Slot: first in the coach v3 queue. Trust-scored principles (c12) and the writer (c10) follow.
- Owner of code: the build loop. This file is a plan only.

## Coach v3 target (shared by c11, c12, c10)
- Pipeline: certified detector findings, then combiner v2 ranks reasons, then the writer states them.
- End gate on the G2f2 test set, same judge:
  - False claims at or under 1.7% (the template coach).
  - Quiet mistakes with a certified positional reason: 40% or more of answers. Templates and the answer plan state none today.
  - Blind preference over each current coach: 60% or more of 100 answers. Claude reads all, Shrish spot-checks 20.
- Each part has its own gate first. The end gate runs once all three pass.
- The end gate is fixed. The pipeline is not (Shrish, 2026-12-17). Any architecture that passes the end gate may replace it, for example the engine-verified lessons in c9 that need no wording.

## Problem
- Combiner v1 (G5m) was an L2 logistic regression on 5 signals. AUC 0.866 on G5d, but only 0.048 over piece count alone, under the 0.05 margin.
- The limit was labels, not the algorithm: 80 labelled findings in G5d. LightGBM also lost.
- It scored "is this finding meaningful" on one board. It did not see what the move changed.

## The idea
- Let the engine label. Every dump position has an eval before and after the played move, and the best move's line.
- Target: the mover's win-chance gap between the played move and the best move (from stored evals), and the slide net loss (c8) for slides.
- Inputs: the change in each detector finding after the played move against after the best move, for both sides. Plus tactical inputs: SEE, threats, checks, king attackers, mobility, phase, piece count.
- Model: an Explainable Boosting Machine. It is a sum of one learned curve per input plus a few pairwise terms. Each input's term is its share of the predicted gap.
- Use: a finding's term becomes its evidence in the answer plan. A positional reason competes with tactics on win-chance points, not a flat impact of 2.
- Why EBM: published accuracy close to boosted trees, and each term is a readable curve. That suits "explain why" and the interviews ([InterpretML paper](https://arxiv.org/pdf/1909.09223), [repo](https://www.github.com/microsoft/interpret)). Vendor benchmarks only, so the baseline below checks it.

## Data
- Dump positions v2, 2026-11, train split. 200,000 quiet moves (no capture or check in the first 4 plies of either line) and 200,000 others, md5 order. Laptop runs use `--limit`.
- Detector inputs from `premove_chess.concepts` on three boards: before, after played, after best.
- Held-out: test split games only.

## Gates (set before the run)
1. Fidelity: on held-out quiet moves, the EBM explains 0.05 more variance of the gap than a baseline of piece count, phase and SEE. Fail: stop.
2. Labels: on G5d (Shrish's audit) and label round 2, "term above 0" scores AUC 0.85 or more, and 0.05 or more over piece count. This is the margin v1 missed.
3. Audit: on the 120 G6 rows already read (rounds 1 to 3 and pawns), keeping rows whose concept term is in the top 2 reasons raises agreement to 24 of 30 on a fresh sample (bucket 13, seed 13).
- Challenger: LightGBM with SHAP on the same inputs. It wins only if it gains 0.03 AUC on gate 2. Interpretability is the tie-breaker.

## Steps (in order)
1. Tests first: `packages/chess-core-py/tests/test_concept_delta.py`. Three-board delta on hand-built boards.
2. `packages/chess-core-py/src/premove_chess/concept_delta.py`: the input row for one move.
3. `ml/src/premove_ml/concept_ebm.py`: build rows with DuckDB, train, run the three gates, write a model card `ml/model-cards/concept-ebm.md`.
4. Export: the EBM's lookup tables as JSON. Scoring is a sum of table reads, so serving needs no new dependency in Python or TypeScript.
5. On pass, a separate plan wires the terms into `coach_facts` and the answer plan.

## New dependencies
- `interpret` (MIT), offline training only in `ml/`. Reason: EBM training. LightGBM cannot fit additive terms with pairwise caps. Serving reads exported JSON.

## Risks
- Engine-label noise: two equal engine runs disagree on 1 label in 5. Use win-chance gaps, many rows, and gate on held-out rates.
- Detector false findings flow into inputs. Gate 2 uses audited labels.
- Out of scope: neural concept probes (deferred, c8 rank 5).
