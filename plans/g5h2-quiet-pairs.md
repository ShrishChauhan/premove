# Plan: G5h round 2, quiet pairs

- Status: built 2026-12-14. Gate fail. Self-reviewed, build thread, no Cowork step.
- Source: `plans/g5h-contrast-pairs.md` (round 3 gate fail) and its card note "Next step". Branch `feat/g5h2-quiet-pairs`.
- Problem: all 6 unclear pairs of round 3 fail one way. Board A holds a bigger story than the concept: a king attack, a pawn about to queen, or a tactical melee.
- Fix: both boards of a pair must be quiet. The pair rule, grades and labels stay as built.

## Quiet rule
A position is quiet when every check below passes. The first failing check names the reason.
1. Check: the side to move is not in check.
2. Capture: no piece of either side (king out) stands attacked by the other side and either undefended or attacked by a cheaper piece. This is a simple stand-in for SEE. Pins and x-rays are ignored. Both sides count, so a hanging piece of the side to move also fails.
3. Pawn: no pawn stands on its 6th or 7th rank (White ranks 6 and 7, Black ranks 3 and 2).
4. King: no king has the enemy queen plus one more enemy knight, bishop or rook attacking its zone. The zone is the king square and the squares next to it. Pawns and the king do not count as the second attacker.
5. Eval: the stored eval before the move is level. The dump column is `eval_before_cp`, within 150 cp either way. A mate score (`eval_before_mate`) or no score fails.

## Build
- `load_positions` also reads `eval_before_cp` and `eval_before_mate`.
- `quiet(board, cp, mate)` returns an empty string or the failing check's name.
- The build drops positions that fail, before candidates. `summary.json` counts drops per check.
- Default output folder: `ml/data/contrast-pairs-v2` (gitignored). The v1 folder stays as it is.
- Rows read: 3000 as before. If the quiet pool gives fewer than 30 pairs, raise `--limit` and state the value. Seed 1.

## Labelled check
- As round 3. Claude reads every pair as boards and writes `review.json` with a reason for each pair.
- Gate, fixed before the run: 85% of 30 pairs clear (26 of 30).
- On a pass: `--sample-audit` writes `contrast-pairs-v2/audit` with the label-round sampler. Labels stay hidden.

## Files
- `ml/src/premove_ml/contrast_pairs.py`: `quiet`, eval columns, drop counts, v2 folder.
- `ml/tests/test_contrast_pairs.py`: tests first. One test per quiet check, plus a quiet board that passes.
- Docs: `ml/model-cards/concepts.md` ("Round 2: quiet positions"), `plans/research-queue.md`, `docs/product/design-notes.md`, `docs/process/session-log.md`.

## Checks
- `uv run --package premove-ml python -m premove_ml.contrast_pairs --build --dump <main checkout dump folder> --out ml/data/contrast-pairs-v2`: 30 pairs or a stated shortfall.
- `uv run ruff format`, `uv run ruff check`, `uv run mypy ml/src ml/tests packages/chess-core-py`.
- `uv run --package premove-ml pytest ml/tests -q --tb=short -p no:cacheprovider --basetemp <worktree tmp>`: all pass.

## Size
About 60 lines of code, 60 of tests, 40 of docs. One PR.

## Self-review (docs/process/review-checklist.md)
1. Scope: the quiet filter and one rebuild. No item type, no web code. Pass.
2. Fixed decisions: offline Python. The stored dump eval is read, no engine runs. Pass.
3. Dependencies: none. python-chess and DuckDB exist already. Pass.
4. License: no copied code. Pass.
5. Security: no endpoint, no secret. Pass.
6. Tests: named above, written before the code. Pass.
7. Done means: each check has a command and a target. Pass.
8. Size: under 300 lines. Pass.
9. No speculative code: the filter serves this rebuild only. Pass.
10. Plain language: each check is one sentence. Pass.
11. Docs: named above. Pass.

## Decisions for Shrish
- None before the build. Round 1 sample in `contrast-pairs-v1/audit` stays untouched.

## Result (2026-12-14)
- 2891 positions, 459 quiet. Drops by first failing check: check 292, capture 1264, pawn 151, king 89, eval 636.
- 30 pairs, seed 1, 3000 rows: 8 hole, 7 outpost, 1 half-open file, 0 open file, 7 isolated, 7 backward.
- Claude's board reading: 24 of 30 clear (80%). Gate fail.
- Unclear: 3 board A tactics (pairs 11, 21, 24), 2 reach gaps on board B (pairs 3, 18), 1 pair of pawn endings (pair 28).
- No audit sample, since the gate failed.
