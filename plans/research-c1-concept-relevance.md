# Plan: does the engine care about this concept?

- Status: approved 2026-12-13 (research cycle 1). Build order in `research-cycle-01-index.md`.
- Suggested session: one G row plus one H row (offline measure first, runtime later).
- Fields: explainable ML (SARFA, Puri et al. 2020: perturb one feature, keep it only if the chosen move's value changes and other moves' values do not) and causal inference (the but-for test).

## Problem
- Presence is solved: the detectors list what the rules define. Relevance is not: research-02 card 2 named it, and G5d confirmed it.
- H5 shows Stockfish's pawn terms move in 3% or fewer positional mistakes. A static term cannot say that this hole mattered in this game.

## Idea
- For each finding, build one edited board that removes the concept and keeps the rest:
  - Hole or outpost: add a pawn of the other side that covers the square, on a legal empty square of an adjacent file.
  - Open or half-open file: add a pawn of the side on the file.
  - Weak pawn (isolated, backward): add a supporting pawn on an adjacent file.
- Relevance: the eval change between the real board and the edited board, from the side's view, at a fixed shallow depth.
- SARFA's second part: also check the best move. A concept is specific when the edit changes the best move's value more than it changes other moves' values.
- The edit makes an unreal board. That is acceptable for an internal score. The coach never shows the edited board.

## Measure first (offline, laptop then Kaggle)
- G5d labels: does relevance separate the 30 "not meaningful" findings from the rest? Report the area under the ROC curve.
- Gate, fixed before the run: AUC 0.75 or more, and a threshold that keeps 90% of meaningful findings.
- Pass: the coach states a concept only above the threshold. Fail: keep the reach test alone and record why.

## Runtime cost (only after the gate passes)
- One shallow search per finding, at most 4 findings per position. The browser already runs analysis on open. Estimate on the mid phone with the G2c probe page before any build.

## Risks
- Adding a pawn changes material by one pawn. Compare against a control edit: the same pawn on a far square that touches no concept.
- Licence: method only. No code taken from the SARFA repo.
