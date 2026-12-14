# Plan: G5j concept use, offline measure

- Status: built 2026-12-14. Gate fail. Self-reviewed. Build thread, no Cowork step.
- Source: `plans/research-c3-concept-use.md` (cycle 3). Branch `feat/concept-use`.
- Folded in from the cycle 3 index: the matched control for G5g relevance (row 6) and lever salience (row 10).
- Problem: G5g asked "does the eval care?" with a pawn edit. AUC 0.441, gate fail. Not-meaningful findings sit on emptier boards.

## Build
1. Tests first in `ml/tests/test_concept_use.py`: the benefiting side per kind, each use rule on hand-built lines, the weighted use score, control squares, the center rule and the lever rule.
2. New module `ml/src/premove_ml/concept_use.py`. It reuses `Finding`, `labelled`, `edit`, `auc`, `threshold`, `search` and the constants of `concept_relevance.py`.
3. `uses(board, pv, finding)`: walk the first 10 plies of one engine line. True when the benefiting side does the concept's action.
   - Hole: the other side benefits. Outpost: its own side benefits. A knight, bishop, rook, queen or king of that side lands on the square.
   - Open or half-open file: a rook or queen of the benefiting side ends a move on the file. An open-file claim names no side, so either side counts.
   - Isolated or backward pawn: the other side benefits. Its moved piece attacks the pawn, captures it, or lands on its stop square. The rule stops once the pawn leaves its square.
   - Lever: its own side plays the push.
4. `use_score(board, lines, finding)`: weights 3, 2 and 1 by line order. The weighted share of lines that use the finding. Missing lines drop out of the sum.
5. Matched control, no gate: `controls(board, finding, 4)` adds a control pawn on up to 4 far files, the best G5g control square on each file. The concept edit's rank is the share of controls whose eval change is smaller, ties half. The change is the size of edited minus real, from the mover's view.
6. Baselines on the same claims: the piece count of the board, and a center rule. The center rule is 1 for a square on c3 to f6 or a file c to f.
7. Runs: depth 12, MultiPV 3, 2 engines, a new game before each search. The whole run happens twice. The card reports the AUC gap between runs.
8. Levers: every lever the detector reports on the labelled positions. Report the share with use score 0.
9. Output `ml/data/sts/concept-use-v1`: `rows.csv`, `levers.csv` and `summary.json`.

## Gate (fixed in the research plan, before any run)
- Labels: the 80 G5d claims from G5g (51 meaningful, 29 not). Same note-phrase rule.
- Pass needs all three on run 1:
  - Use score AUC 0.75 or more.
  - Use score AUC at least 0.05 above the piece-count AUC.
  - The threshold that keeps 90% of meaningful claims removes 8 or more of the 29 not meaningful.
- No gate: the 60 claims the detectors still report, per kind, the matched control AUC, the center AUC and the lever share.
- Pass: a later G row lets the coach state a concept only above the threshold. Fail: concepts stay ungated. Relevance work stops until a label round adds 30 or more not-meaningful findings.

## Choices
- Piece count counts every piece on the board, pawns and kings included.
- A line shorter than 10 plies is read as far as it goes.
- The matched control reuses G5g edits. A finding with no edit or fewer than 2 controls gets no rank.
- Shrish's pair answers (`contrast-pairs-v1/audit`) are not part of this gate. A pair test would need its own plan.

## Files
- `ml/src/premove_ml/concept_use.py`, `ml/tests/test_concept_use.py`.
- Docs: `ml/model-cards/concepts.md`, `plans/research-queue.md`, `docs/product/design-notes.md`, `docs/process/session-log.md`.
- `packages/chess-core` and `chess-core-py` do not change.

## Checks
- `uv run --package premove-ml python -m premove_ml.concept_use --audit <main checkout>/ml/data/sts/label-audit-v1 --engine <main checkout>/node_modules/stockfish/bin/stockfish-19-lite-single.js`: writes `summary.json` with both runs and the gate. Target: under 20 minutes.
- `uv run ruff format`, `uv run ruff check`, `uv run mypy ml/src ml/tests packages/chess-core-py`: clean.
- pytest for `packages/chess-core-py/tests` and `ml/tests` with `-p no:cacheprovider`: all pass.

## Size
About 200 changed lines of code and 120 of tests.

## Self-review (docs/process/review-checklist.md)
1. Scope: the research plan's design only. Offline, no coach change. Pass.
2. Fixed decisions: offline Python. The product engine build runs in Node for this check only. Pass.
3. Dependencies: none. python-chess and the npm Stockfish build exist already. Pass.
4. License: no engine code copied. Method ideas from the cited papers only. Pass.
5. Security: no endpoint, no secret. Pass.
6. Tests: named in step 1, written before the code. Pass.
7. Done means: each check has a command and a target. Pass.
8. Size: under 400 lines. Pass.
9. No speculative code: no coach gate, no port. Pass.
10. Plain language: each rule is one sentence. Pass.
11. Docs: named above. Pass.

## Decisions for Shrish
- None before the build.

## Result (2026-12-14)
- 82 claims on 37 positions. The gate reads the 80 that G5g scored (51 meaningful, 29 not). 2 runs, 28 seconds with 2 engines.
- Use AUC 0.725, piece count 0.770, margin minus 0.045. The 90% threshold is 0 and removes 0 of 29. Gate fail on all three.
- No line uses a not-meaningful finding. Only 23 of 51 meaningful findings get used.
- Still reported (49 and 11): use AUC 0.735, piece count 0.715, center 0.761. No gate.
- Matched control AUC 0.443. Center AUC 0.572. Two runs gave identical rows.
- Levers: 53 of 63 have use score 0.
- Decision (from the research plan): concepts stay ungated. Details: `ml/model-cards/concepts.md`, "Concept use (G5j)".

## Decisions for Shrish (after the build)
- Relevance work stops until a label round adds 30 or more not-meaningful findings, as the gate says.
- Option A (recommended): the next concept label round samples findings with use score 0. They hold every not-meaningful label so far, so the round finds new ones fast.
- Option B: a deeper or longer line read for holes and outposts. It costs engine time and the per-kind samples stay small.
