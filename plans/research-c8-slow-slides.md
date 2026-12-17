# Research plan: slow slides, positional loss over several moves (cycle 8)

- Status: approved (research loop, 2026-12-17). Built 2026-12-17: frame test fails, slide noise and read gates pass, name gate fails. Idea from Shrish (2026-12-17): positional ideas move the eval a little at a time, tactics move it at once. The analysers and coach should treat the two differently.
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

## Result, step 1: frame test (2026-12-17)
- Both rules ran on inaccuracies: drop 5 to under 10, bucket 11, seed 11. Same engine, depth 12, 2 engines and quiet-line checks as the G6 rounds. Rows live in `ml/data/outpost-audit-frame`, `-frame-b` and `ml/data/pawn-audit-frame` (gitignored).
- Outpost v3: bucket 11 gave 13 rows from 696 candidates. Bucket 13, seed 11 added the last 17 rows, as round 3 did with bucket 9. Bucket 12 stays for the slide audit.
- Pawn v1: 894 candidates, 30 rows from bucket 11.
- Claude read each row on the board with the G6 rubric.

| Rule | Frame | Agree | Gate (24 of 30) |
|---|---|---|---|
| Outpost v3 | mistakes (round 3) | 17 of 30 | fail |
| Outpost v3 | inaccuracies | 21 of 30 | fail |
| Pawn v1 | mistakes (G6c) | 8 of 30 | fail |
| Pawn v1 | inaccuracies | 9 of 30 | fail |

- Outpost reads. Agree: 1, 2, 3, 5, 6, 7, 9, 10, 12, 13, 14, 15, 17, 18, 19, 20, 22, 25, 26, 29, 30. Disagree with the story:
  - Row 4: the d4 knight is traded off by ply 6. The f-pawn break decides.
  - Row 8: Nd5 threatens Nxf6+, a fork of king and queen. Re1 allows Qh3 with a mate threat on g2.
  - Row 11: Bh5 walks into g4 and Bg5xf6. The knight leaves d4 by ply 5.
  - Row 16: Nd4 covers e2 so the g3 queen is not chased. Queen safety, a defence story.
  - Row 21: the fight is over the White knight on d6. The c5 square plays a small part.
  - Row 23: c4 hands Black the b5 lever and e5. Nd4 comes in both lines.
  - Row 24: Bb5 shields b3 from the b8 rook. Defence, with a passed a-pawn.
  - Row 27: a king hunt on e7 and a loose knight on b3. Material changes hands at ply 6.
  - Row 28: Nd4 drives the queen off f3 and the g4 pawn falls. Material, not the square.
- Pawn reads. Agree: 4 (b3 hole under Qb6 and Na5), 5 (Na6-c5 blockades with tempo), 9 (Ne6-f4 hits h3), 10 (Bf4 hits d6, Nd5 lands), 15 (Qh4 hits f4 at once), 20 (Bd5 sits on the stop square), 22 (Qg5 lands in front of g6), 26 (Nd4xc6 picks up a doubled pawn), 30 (Qd6 and Bf5 hit d3).
- Pawn misses by story:
  - The pawn was weak before it moved (6): rows 14, 17, 18, 25, 27, 28. The G6c rule flaw again.
  - Tactics and invasions (6): rows 1 (Rd7), 3 (Rd7 and Bf6), 8 (Nb4 and the a4 pin), 11 (the long diagonal to a8), 12 (h5-h4 on the g3 bishop), 21 (Bd3 stops castling).
  - Piece activity or king play (5): rows 6, 13, 16, 23, 24.
  - Levers or timing (4): rows 2, 7, 19, 29. Row 19's best line plays g4 two moves later.
- Reading: inaccuracies lift the outpost rule by 4 rows. A pass needed 7 more. The pawn rule barely moves. The sample frame explains part of the outpost gap and little of the pawn gap. The rules themselves still mistake tactics and defence for structure.
- Decision: no tag ships for inaccuracies. Step 2 goes ahead as planned.

## Result, steps 2 to 5: slow slides (2026-12-17)
- Rule, tests and audit as planned. Two fixes before the read:
  - The dump's `mover` column holds `w` or `b`. The audit now reads the mover from the FEN.
  - The dump scores from ply 3, and a game's last move has no eval after. Both used to drop the whole side, so no White side got through. The audit now skips them.
- The first run held Black slides only. It is kept as `ml/data/slide-audit-v0-black-only` and is not the gate sample.
- Sample: dump positions v2, 2026-11, rapid, bucket 12, seed 12. 400 games per band. 70 of 400 games had a slide at 1200, 93 of 400 at 1600. 15 slides per band, one per game. About 12 minutes with 2 engines, most of it the DuckDB load.
- Rows live in `ml/data/slide-audit-v1` (gitignored). Each holds both FENs, the moves, dump and re-scored win chances, the best line at each own move and the detector diff.
- Claude read each slide on the board: the start, every own move with its best line, and the end.

| Gate | Result | Target | Verdict |
|---|---|---|---|
| Noise: re-scored net loss of 8 or more | 25 of 30 | 24 of 30 | pass |
| Read: a positional story explains the slide | 27 of 30 | 24 of 30 | pass |
| Name: the detector diff names that story | 6 of 30 | 18 of 30 | fail |

| Row | Side, plies | Re-scored net | Read | Reason | Named |
|---|---|---|---|---|---|
| 1 | White 9-15 | 15.0 | agree | d3 instead of d4, then the bishop for a knight and doubled c-pawns. c6 kicks Nd5 | yes |
| 2 | Black 8-14 | 8.0 | disagree | b6 leaves c6 for Ne5-c6, a fork of the queen and the e7 bishop | no |
| 3 | Black 22-26 | 7.1 | agree | Bishop trades let the White king reach e2 and the rooks take the d-file | yes |
| 4 | Black 52-56 | 20.0 | disagree | The first move misses Ra4 and Rxe4, a pawn won by force | no |
| 5 | Black 40-46 | 13.3 | agree | Rook ending. Rd8 and Kd6 stay passive where Re8-e2 was active | no |
| 6 | Black 44-48 | 13.3 | agree | Nxe3 was missed. The a-pawn runs to a4 and is fixed by Qa5 | no |
| 7 | Black 6-10 | 13.7 | agree | h6, a6 and b5 lose time while White castles and plays d4 | no |
| 8 | White 21-25 | 12.6 | agree | h3, a3 and Rb1 each skip the e4 break | no |
| 9 | White 3-13 | 8.2 | agree | c3, e3, h3 and g3 build nothing. The c4 break never comes | no |
| 10 | Black 4-14 | 12.6 | agree | a5-a4 and f6 lose time. The c5 break never comes | no |
| 11 | Black 6-20 | 8.4 | agree | Bxf3 gives up the bishop pair. White gets e4, the g-file and long castling | yes |
| 12 | White 7-21 | 15.1 | agree | d5 overreaches. Bishop trades and Ng5 hand Black an active queen on f5 | no |
| 13 | Black 2-16 | 15.1 | agree | Ng4 wanders and dxc4 gives up the centre. White builds c4 and d4 | no |
| 14 | White 13-23 | 9.7 | agree | The dark bishop wanders g5-h4-g3 behind e5. Black gets the h-file | no |
| 15 | White 19-23 | 13.2 | agree | exd5 opens the centre with the king on e1. Qa5+ follows | no |
| 16 | Black 18-28 | 14.7 | agree | Slow queenside play while e4-e5, Ne4 and Bc2 with Qd3 aim at h7 | no |
| 17 | White 37-41 | 20.1 | agree | The d5 break is missed. Qg4 lets f5 hit the e4 centre with tempo | no |
| 18 | Black 16-22 | 10.5 | agree | g5 weakens the kingside. The White bishop settles on e5 | no |
| 19 | White 25-29 | 14.5 | agree | Nxf6+ and Bxd5 trade the bishop pair for nothing | yes |
| 20 | White 89-93 | 14.6 | agree | Rook ending. b3 leaves a3 isolated and the Ra4 active | yes |
| 21 | White 25-39 | 13.4 | agree | Rc1 is passive. White avoids the queen trade and Black mends the c-pawns | yes |
| 22 | Black 10-16 | 10.5 | agree | d6 instead of d5. White builds Bg2, castles and plays e4 | no |
| 23 | Black 20-26 | 7.5 | agree | Bxa3 was missed. Ne4-g3xe2 trades a knight for a passive bishop | no |
| 24 | White 39-45 | 5.5 | agree | Rab1 and h3 skip the a4 lever. Black's f5 break follows | no |
| 25 | White 29-43 | 15.9 | agree | g4 and h4 with the king on h3. Black's bishops rake the long diagonals | no |
| 26 | Black 6-12 | 13.9 | agree | d4 and e5 gain space and send the f6 knight home | no |
| 27 | White 13-25 | 15.9 | agree | e5 goes forward without f4. Re8 and Qh6 turn it into a target | no |
| 28 | Black 24-28 | 6.9 | agree | The queen loses time on c7 and b6. Bf4 and Nc4 gain tempi on it | no |
| 29 | Black 50-58 | 11.1 | disagree | A king hunt on b6 with Ne6 and Bc5+. Black starts lost at depth 12 | no |
| 30 | White 23-29 | 6.6 | agree | Nf4, Be2 and Rhe1 drift. Qg3 and Nh5 were the active plan | no |

- Noise misses: rows 3, 23, 24, 28 and 30 drop under 8 points at depth 12. All five still read as positional drift.
- Read misses: two hidden tactics (rows 2, 4) and one king hunt that starts outside the 20 to 80 band at depth 12 (row 29).
- Name misses: the diff names a symptom, or nothing, for 24 rows. It has no words for time, lost levers, a passive rook or a wandering piece. Most of the 27 positional stories are of those kinds.
- 10 of 30 slides start before move 10. Their story is slow development or a missed central break.

## Decision from the gates
- The unit works. Slides are real at depth 12, and they are positional in 27 of 30 reads. Shrish's idea holds in the data.
- Detector names do not. The coach shows a slide by its plies and net loss, with no concept name. This matches the plan's PR 3 without the name.
- The on-pass PRs below go ahead, each with its own plan. PR 2 (TypeScript port and the leak behind a flag) comes first.
- Opening slides need their own copy, such as "slow development". A later plan can test a phase split.
