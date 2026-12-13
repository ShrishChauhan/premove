# Plan: G5g concept relevance, offline measure

- Status: built 2026-12-14. Gate fail. Self-reviewed, build thread, no Cowork step.
- Source plan: `plans/research-c1-concept-relevance.md` (approved). Branch `feat/concept-relevance`.
- Scope: the "Measure first (offline)" part only. No runtime or browser code.

## Goal
Measure whether a remove-the-concept engine probe separates the findings Shrish marked "not meaningful" from the rest. Decide pass or fail against a gate fixed before the run.

## Sample (fixed before the run)
- Source: the G5d audit folder `ml/data/sts/label-audit-v1`. Read only. Nothing is written there.
- Kinds with an edit: hole, outpost, open file, half-open file, isolated pawn, backward pawn.
- Labels: each labelled claim of those kinds with the verdict "correct". "Not meaningful" when its note holds one of: not meaningful, irrelevant, minor, no knight, no piece, endgame, rim square, weak pawn, not a hole, not relevant, rank low. Else meaningful.
- Primary sample: every such claim, read from its own text (side, square or file). About 29 not meaningful and 53 meaningful. This is the plan's "30 not meaningful" set.
- Secondary sample, no gate: the claims that `premove_ml.sts_agreement.findings` still reports on the same board. Matched by position, kind and square or file, as `label_rounds._key` does. G5e dropped many not-meaningful holes and outposts, so this set is smaller.
- An old open-file claim names no side. Its side is the side to move.

## Edits
Each edit adds one pawn on an empty square, ranks 2 to 7. Candidates go from the pawn's own back ranks forward. The first candidate that gives a valid board wins. Valid means `board.is_valid()` and at least one legal move. A finding with no valid candidate is skipped and counted.
- Hole of a side on a square: a pawn of that side on an adjacent file, behind the square. The square is then a square that side's pawn can attack later.
- Outpost of a side on a square: a pawn of the other side on an adjacent file, behind the square from its view.
- Open or half-open file of a side: a pawn of that side on the file.
- Isolated or backward pawn: a pawn of the same side on an adjacent file. Order: one rank behind (it defends the pawn), level, then further back.
- Note: the source plan says "a pawn of the other side" for holes too. In `premove_chess.concepts` a hole belongs to the side whose pawns cannot cover it. Only that side's pawn removes it.
- Control edit: a pawn of the same colour as the edit pawn, on a valid empty square two or more files away from the target file. Pick the square that changes the fewest detector findings, then the farthest file, then the back rank first.

## Engine
- Reuse `premove_ml.think_lines.open_engine`: the product build `stockfish-19-lite-single.js` in Node, 1 thread, 16 MB hash.
- Fixed depth 12. A new game (`ucinewgame`) before every search, so hash state does not carry over.
- Scores in centipawns, mate as 10000, clipped to plus or minus 1000.
- At most 2 engine processes.

## Scores
- Relevance: (real minus edited) minus (real minus control), from the concept side's view. That equals control minus edited.
- Its sign flips with the concept: removing a weakness helps the side, removing an asset hurts it. The gate uses the size of the change, `abs(relevance)`.
- Specificity (SARFA part 2, no gate): take the top 3 root moves of the real board (multipv 3). Search them as root moves on the edited and the control board. Per move, change = control value minus edited value, from the mover's view. Specificity = abs(change of the best move) minus the mean abs(change) of the other moves. Moves illegal on either board drop out.

## Gate (fixed before the run)
- On the primary sample: ROC AUC of `abs(relevance)` for meaningful against not meaningful, 0.75 or more.
- Threshold: the highest value that keeps 90% or more of the meaningful findings. It must remove at least one not-meaningful finding.
- AUC by plain ranks (Mann-Whitney with average ranks for ties). No new dependency.
- Report: AUC, threshold, not-meaningful findings removed, sample sizes, skipped edits, and the specificity AUC.
- Small sample: about 29 not meaningful. One AUC point moves with one or two findings. The card says so.
- Pass: the coach states a concept only above the threshold. That is a later build. Fail: keep the reach test alone and record why.

## Files
- `ml/src/premove_ml/concept_relevance.py`: edit builders, control edit, AUC, threshold, label reading, engine run, CLI.
- `ml/tests/test_concept_relevance.py`: tests first. Edit builders give valid boards and the concept leaves `premove_chess.concepts`. Control keeps it. AUC on known cases. Threshold. Note matching.
- Output: `ml/data/sts/relevance-v1/rows.csv` and `summary.json` (data folder, not tracked).
- Docs: `ml/model-cards/concepts.md` (Relevance (G5g) section), `plans/research-queue.md`, `docs/product/design-notes.md`, `docs/process/session-log.md`.

## Checks
- `uv run --package premove-ml python -m premove_ml.concept_relevance --audit <G5d folder> --engine <stockfish-19-lite-single.js> --limit 5`: smoke run.
- The same without `--limit`: full run, under 20 minutes.
- `uv run ruff format --check`, `uv run ruff check`, `uv run mypy ml/src ml/tests packages/chess-core-py`.
- `uv run --package premove-ml pytest ml/tests -q --tb=short -p no:cacheprovider --basetemp <worktree tmp>`.

## Size
Planned about 350 lines. Built: about 400 code and 150 tests, plus docs. One module and its tests, so one PR.

## Self-review (docs/process/review-checklist.md)
1. Scope: the offline measure only. No runtime code. Pass.
2. Fixed decisions: Stockfish runs as the product's separate worker file in Node. Offline only. Pass.
3. Dependencies: none. python-chess and the pinned npm Stockfish exist already.
4. License: method from Puri et al. 2020. No code from the SARFA repo. Stockfish is not copied. Pass.
5. Security: no endpoint, no secret. Pass.
6. Tests: named above, written before the code. Pass.
7. Done means: each check has a command and a target. Pass.
8. Size: under 400 lines. Pass.
9. No speculative code: no runtime hook, no browser code. Pass.
10. Plain language: Decisions below. Pass.
11. Docs: named above. Pass.

## Result (2026-12-14)
- Primary sample: 51 meaningful, 29 not meaningful. AUC 0.441. Gate fail.
- The 90% threshold is 10 cp. It keeps 47 of 51 meaningful and removes 1 of 29 not meaningful.
- Still-reported subset: 49 and 11, AUC 0.431. Specificity AUC 0.429.
- 2 edits found no valid square. 82 claims on 37 positions. 40 seconds with 2 engines. A second run gave the same rows.
- Likely reason: not-meaningful findings sit on emptier boards. One pawn moves the eval more there.
- Decision from the plan: keep the reach test alone. Recorded in `ml/model-cards/concepts.md`.

## Decisions for Shrish
- None before the run. The gate decided: fail.
- Open choice: retry later with a phase-matched control, or drop the probe. Recommended: drop it for now. The contrasting-cases row does not depend on it.
