# Research plan: does the engine's line use the concept? (cycle 3)

- Status: approved (cycle 3). Research loop, under the 2026-12-13 autonomy grant.
- Slot: after the pair differential plan. Replaces the G5g follow-up "phase-matched control or per-kind test".
- Owner of code: the build loop. This file is a plan only.

## Problem
- G5g asked "does the eval care?" with a pawn edit. AUC 0.441, gate fail at 0.75. It points the wrong way.
- Likely cause: not-meaningful findings sit on emptier boards (median 12 pieces against 19). Any extra pawn moves the eval more there.
- Levers average about 2 per position. A coach would not name most of them. No test yet tells which ones matter.

## Field and sources
- Problem inversion: "Which finding would a strong player never say?" One that no good line uses.
- Search-tree explanation. Schut et al. (2025) keep only AlphaZero concepts a student agent can learn to use. "Communicating Chess Strategies in Natural Language" (arXiv 2607.11486, CC BY 4.0) builds a strategy tree from Stockfish best replies and judges a description by whether a solver plays better with it.
- Epidemiology, matched case-control studies. Compare each case with controls from the same stratum, so a shared confounder cancels. Here the stratum is the position itself.

## Design
1. Use test, per finding. Run the product engine at depth 12, MultiPV 3, and read 10 plies of each line.
2. A line uses a finding when the side that benefits does the concept's action:
   - Hole or outpost: a piece of the benefiting side lands on the square.
   - Open or half-open file: a rook or queen of the benefiting side moves onto the file.
   - Isolated or backward pawn: the other side attacks the pawn, or a piece lands on its stop square.
   - Lever: the lever push is played.
3. Use score: the share of the 3 lines that use the finding, weighted by line order (3, 2, 1). Ties are fine for AUC.
4. Matched control, secondary, no gate. For each finding, run the G5g edit on 4 control pawns in the same position. Report the concept edit's rank among them, and its AUC.
5. Baseline: the piece count alone, scored as an AUC on the same claims.

## Gate (fixed before any run)
- Labels: the 80 G5d claims from G5g (51 meaningful, 29 not). Same note-phrase rule.
- Pass needs all three:
  - Use score AUC 0.75 or more.
  - Use score AUC at least 0.05 above the piece-count AUC.
  - At the threshold that keeps 90% of meaningful claims, it removes 8 or more of the 29 not meaningful.
- Report the same numbers on the 60 claims the detectors still report, with no gate.
- Levers have no labels yet. Report the share of levers with use score 0, for the next label round.
- Pass: the coach states a concept only with use score above the threshold, in a later G row. Fail: concepts stay ungated. Relevance work stops until a label round adds 30 or more not-meaningful findings.

## Size
- About 250 changed lines in `premove_ml` plus tests, offline only. No port change until the gate passes.
- Engine: about 80 positions at depth 12, MultiPV 3. Under 5 minutes with 2 engines.

## Risks
- Depth 12 lines are short. Holes pay off late, so the test may miss them. The per-kind table shows this.
- Two equal engine runs disagree on 1 label in 5. Run twice and report the AUC gap.
- 29 not-meaningful findings is a small sample. One finding moves the AUC by a few points.
- Devil's advocate: the line may use squares because they are central, not because of the concept. Proof: the piece-count margin fails, or a center-square baseline scores as well. Add the share of central squares (c3 to f6) to the report.

## Sources
- Schut et al., concept discovery and transfer in AlphaZero: https://arxiv.org/abs/2310.16410
- Communicating Chess Strategies in Natural Language (2026): https://arxiv.org/abs/2607.11486
- McGrath et al., chess knowledge in AlphaZero: https://arxiv.org/abs/2111.09259
