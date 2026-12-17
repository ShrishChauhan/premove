# Research plan: slow slides, positional loss over several moves (cycle 8)

- Status: approved (research loop, 2026-12-17). Idea from Shrish (2026-12-17): positional ideas move the eval a little at a time, tactics move it at once. The analysers and coach should treat the two differently.
- Slot: next G6 step. It replaces options A to C in `plans/g6c-pawn-weakness.md`. G6 part 3 (positional leaks) builds on its gate.
- Owner of code: the build loop. This file is a plan only.

## Problem
- Every analyser stage keys on one move: `mover_drop` per move, then `MISTAKE_DROP` (10 points) picks what the coach and the audits see.
- Four G6 audits sampled only moves with a drop of 10 or more. They read 13, 18, 17 and 8 of 30 (PRs 238, 240, 242). The misses were tactics, king safety, defence and levers.
- Shrish's point explains the misses. A single move that loses 10 points is mostly tactical. Positional loss arrives as several small drops. So the sample frame held few positional stories to find.
- H5 agrees: structure terms (pawns, passed, space) fell by 25 cp in 3% or fewer of single-move mistakes. Threats and king safety dominate one-move gaps.

## Evidence from the dump (2026-12-17, 2 of 98 shards, DuckDB summary only)
- Moves from undecided positions (mover win chance 10 to 90). Share of lost win chance that comes from moves under the mistake line:

| Band | Moves | From drops under 10 | From drops 2 to 10 |
|---|---|---|---|
| 800 | 426,410 | 22% | 18% |
| 1200 | 921,127 | 28% | 23% |
| 1600 | 947,753 | 35% | 28% |
| 2000 | 340,207 | 42% | 32% |

- Quiet slide: 4 own moves in a row, none 10 points or more, piece count unchanged, start between 20 and 80, and the mover's win chance 10 points lower before the 5th move. This is a net change, so it does not add up clamped noise.
- Share of game sides with at least one quiet slide: 29% at 800, 34% at 1200, 39% at 1600, 42% at 2000. Sides with a single mistake: 45%, 45%, 44% and 42%.
- Reading: slow loss is as common as a single mistake at 2000. It grows with rating, while the coach sees none of it.
- Limit: Lichess server evals vary in depth. Step 2 re-checks each slide with one engine at fixed depth before any read.

## What others do
- Steinitz: accumulate small advantages, then convert. The classic statement of Shrish's idea.
- Lichess accuracy weights each move by the eval volatility of its window. Quiet stretches count less, so it also hides slow loss ([Lichess accuracy](https://lichess.org/page/accuracy)).
- Aimchess reports "advantage capitalization": the share of winning positions a player converts. A trend over a game, not a single move ([Aimchess](https://aimchess.com)).
- Regan and Haworth model skill with two parameters: sensitivity to small value gaps and consistency against big ones ([Intrinsic chess ratings](https://cse.buffalo.edu/faculty/regan/papers/pdf/ReHa11c.pdf)). Positional skill is the first, tactical safety is the second. This backs two separate measures.
- Schut et al. (2023) find AlphaZero's "dynamic concepts" from whole trajectories: the preferred line against weaker lines over several steps, not one position ([arXiv 2310.16410](https://arxiv.org/abs/2310.16410)).
- Kim et al. (NAACL 2025) score concepts with linear probes on Leela's last layer and feed them to an LLM ([arXiv 2410.20811](https://arxiv.org/abs/2410.20811)). Strong results, but it needs a network forward pass per position.
- Guid, Bratko et al. found that raw engine eval terms make poor positional commentary. They learned concepts such as the bad bishop with expert arguments instead ([Automated Chess Tutor](https://www.academia.edu/13351229/Automated_Chess_Tutor)). Our H5 run saw the same sparsity.

## Options, ranked by value over cost

| Rank | Option | Cost | Fits fixed decisions | Verdict |
|---|---|---|---|---|
| 1 | Slow slides as a second unit of analysis: find quiet multi-move slides from evals we already store, name what changed from the slide's start to its end, coach it as a trend | Low. Evals exist, detectors exist | Yes. Engine facts only, browser or worker | Build |
| 2 | Frame test: rerun the outpost v3 and pawn rules on inaccuracies (drop 5 to 10) in quiet positions | Very low. One flag on two scripts | Yes | Build first, as step 1. It tests the cause of the G6 failures |
| 3 | Maia-2 baseline per slide: does a player of the user's rating play the same slide? | Medium. H3 runs Maia-2 behind a flag | Yes | Later. Use it to rank slides once rank 1 passes |
| 4 | H5 eval terms summed over a slide | Medium. GPL binary on Kaggle only | Offline only | Optional offline check inside step 4 |
| 5 | Concept probes on Leela or Maia activations (CCC, Schut) | High. Labels, a network per position, new compute | Strains near-zero hosting | Defer. A portfolio study after launch |

## The rule (shared, tests first)
`premove_chess.slides.find_slides(plies)` in Python first. The TypeScript port waits for the gate.
- Input: one game side's own moves in order, each with FEN before, mover win chance before and the drop.
- A slide is a run of 3 to 8 own moves where:
  1. No move drops 10 points or more (`MISTAKE_DROP`).
  2. The run starts with the mover between 20 and 80.
  3. The net loss is 10 points or more: the mover's win chance before the first move minus before the move after the run.
  4. Material balance is the same at both ends (P 1, N 3, B 3, R 5, Q 9).
  5. The loss holds: two own moves later the mover is still 8 or more points below the start.
- Overlapping runs merge. One slide keeps its biggest-net window.
- Output per slide: first and last ply, net loss, the worst single move, and the detector diff (below).
- Detector diff: the existing `premove_chess.concepts` findings at the slide's start and end. Report findings that appear and stay to the end, for both sides. No new detector.

## Steps (in order, with file paths)
1. Frame test (option 2). Add `--min-drop` and `--max-drop` to `ml/src/premove_ml/outpost_audit.py` and `pawn_audit.py`. Defaults keep today's behaviour. Run each on bucket 11, seed 11, drop 5 to under 10, quiet best and reply lines as today. Claude reads 30 rows each, the same rubric as G6.
   - Gate: 24 of 30 agree on either rule.
   - Pass: the sample frame caused the G6 failures. The tag can ship for inaccuracies only, in a later PR.
   - Fail: record it. Step 2 goes ahead either way.
2. Tests first: `packages/chess-core-py/tests/test_slides.py`. Hand-built sequences: a clean slide, a run broken by a mistake, a run with a capture, a loss that recovers (fails the hold check), a run starting at 90, two overlapping windows, fewer than 3 moves.
3. `packages/chess-core-py/src/premove_chess/slides.py`: the rule above, with the detector diff.
4. `ml/src/premove_ml/slide_audit.py` with a `--limit`. Sample 30 slides from dump positions v2, 2026-11, bands 1200 and 1600, 15 each, one per game, seed 12.
   - Noise check: the product Stockfish build in Node, depth 12, scores the start and the end. Keep slides whose re-scored net loss is still 8 or more. Record the share kept.
   - Write rows to `ml/data/slide-audit-v1` (gitignored): FENs at start and end, the moves, evals, the best line at each own move and the detector diff.
   - Optional: queue the same 30 for the H5 Kaggle kernel and report summed term gaps. Not part of the gate.
5. Claude reads each slide on the board. Agree means: a positional story explains most of the slide (structure, piece activity, king safety built over moves, space, a lost lever), not a hidden tactic.
6. Docs and results (below), then the usual PR steps.

## Gates (set before the run)
- Noise: 24 of 30 slides keep a net loss of 8 or more on re-score. Fail: stop. Slides are eval noise at this depth.
- Read: 24 of 30 agree that a positional story explains the slide.
- Name: the detector diff names the story Claude read in 18 of 30 (60%). Lower than the read gate on purpose: the coach can show a slide with no concept name.

## On pass (later PRs, each with its own plan)
- PR 2: TypeScript port in `packages/chess-core`, and a "slow slide" leak in `report-leak.ts`: share of games with a slide, by phase. Behind a flag.
- PR 3: coach fact `slide`: "From move 14 to move 21 your position slipped from about even to clearly worse, with no single big mistake." Add the detector name only when the name gate passed. Impact from the net loss, so slides compete with tactic facts in the answer plan.
- PR 4: session item from a slide: the own move inside it with the largest gap between best and played. A plan-choice item, as in `coaching-and-curriculum.md`: both moves are safe, one fits the position.
- PR 5: cash-in link. When a mistake follows a slide within 4 own moves, the coach names the slide as the cause and the tactic as the result.
- Transfer proof for slides counts slides per game over weeks, not single moves. One trend fact, like the Monday column.

## Files to create or change (this plan's build)
- New: `packages/chess-core-py/src/premove_chess/slides.py`, `packages/chess-core-py/tests/test_slides.py`, `ml/src/premove_ml/slide_audit.py`, `ml/tests/test_slide_audit.py` (sampling helper only).
- Changed: `ml/src/premove_ml/outpost_audit.py`, `ml/src/premove_ml/pawn_audit.py` (drop flags).
- Docs: this plan's Result section, `ml/model-cards/concepts.md`, `plans/phase-g-h-rows.md` (G6 row), `plans/research-queue.md`, `docs/product/coaching-and-curriculum.md` (Positional ideas: trigger by slide), `docs/product/design-notes.md`, `docs/process/session-log.md`.

## Done means
- `uv run pytest packages/chess-core-py/tests/test_slides.py -q -p no:cacheprovider`: all pass.
- `uv run mypy ml/src ml/tests packages/chess-core-py` and `uv run ruff check`: clean.
- `uv run --package premove-ml python -m premove_ml.slide_audit --limit 30 ...`: 30 rows in under 15 minutes with 2 engines.
- Result section holds the three gate numbers and a read table with one reason per row.

## Size
About 120 lines of rule code, 100 of audit script, 20 of flags, 200 of tests.

## Self-review (docs/process/review-checklist.md)
1. Scope: research build and audit only. Product wiring is named, not built. Pass.
2. Fixed decisions: the engine scores, the detectors name, no LLM decides. Browser-friendly: the rule needs only stored evals and FENs. Pass.
3. Dependencies: none. Pass.
4. License: dump positions are CC0. No engine code copied. Pass.
5. Security: no endpoint. Pass.
6. Tests: written before the rule. Pass.
7. Done means: each check has a command and a target. Pass.
8. Size: under 400 lines. Pass.
9. No speculative code: TS port and coach fact wait for the gate. Pass.
10. Plain language: each rule is one sentence. Pass.
11. Docs: named above. Pass.

## Decisions for Shrish
- None before the build. Thresholds (3 to 8 moves, 10-point net loss, hold check) are first guesses. The noise gate tests them.

## Risks and things out of scope
- Eval noise: server evals vary in depth. The noise gate and the hold check address it.
- Slow tactics: a slide can hide a deep tactic. The read gate counts these as disagree.
- Opponent play: a slide needs an opponent who keeps pressing. A slide against a passive opponent may be smaller. The net-loss rule measures the position, not the result.
- Out of scope: Maia-2 ranking of slides, network concept probes, any UI.

## New dependencies, services or top-level folders
- None
