# Plan: G5a, concept presence detectors in Python

- Status: built 2026-12-11. PR open, waits for review.
- Session: G5a (Phase G). G5 split: G5a Python detectors and fixtures, G5b the TypeScript port, G5c pawn structure classes, G5d STS agreement and 50 hand-labeled positions.
- Branch: `feat/concept-detectors`
- Date: 2026-12-11

## Goal
- Row G5: presence detectors for positional concepts in chess-core, both ports, shared fixtures.
- This part: the Python detectors in `packages/chess-core-py` and the shared fixture file. Board only, no engine.

## Design (`packages/chess-core-py/src/premove_chess/concepts.py`, new)
- Definitions follow the Chessprogramming wiki. The module docstring cites each page.
- Each detector takes a board and returns sorted dataclasses of squares, files and colours, like `relations.py`.
- Ranks count from the side's own back rank ("relative rank").
1. `isolated_pawns`: no own pawn on an adjacent file.
2. `doubled_pawns`: every pawn on a file with two or more own pawns.
3. `passed_pawns`: no enemy pawn ahead on the same or an adjacent file. Own pawns ahead do not matter.
4. `backward_pawns`: not isolated, no own pawn on an adjacent file level or behind, and an enemy pawn attacks the stop square.
5. `open_files`: files with no pawns.
6. `half_open_files`: files with no own pawn and at least one enemy pawn. The colour is the side with no pawn.
7. `holes`: extended-centre squares (files c to f) on the side's 3rd and 4th rank that no own pawn can ever attack.
8. `outposts`: squares on the side's 4th to 6th rank, defended by an own pawn, no pawn on them, that no enemy pawn can ever attack. `piece` names an own knight or bishop on the square.
9. `bishop_pair`: sides with bishops on both square colours.
10. `rooks_on_seventh`: a rook on the 7th rank with the enemy king on the 8th or an enemy pawn on the 7th.
11. `rooks_on_open_files`: a rook on a file with no own pawn. `open` is false on a half-open file.
- Dropped: weak back rank. It needs mate threats, not the board alone.

## Fixtures (`packages/chess-core/fixtures/concepts.json`, new)
- Hand-built FENs with a `note`. Each case lists the detectors it checks, with exact expected lists.
- Edge cases: a-file and h-file pawns, doubled and tripled pawns, a backward pawn with a supporter behind, no sentry, same-coloured bishops, rook on the 7th without a target.

## Steps (tests first)
1. `packages/chess-core-py/tests/test_concepts.py` and the fixture file. One test per case and key. A colour-mirror test runs every case on `board.mirror()`.
2. Add the file to `test_fixture_coverage.py`.
3. The module. Not re-exported from `__init__`, like `relations`.

## Size
- About 200 lines of Python plus tests, and the fixture file.

## Dependencies
- None. python-chess only.

## Docs
- `docs/reference/glossary.md` one line, `docs/product/design-notes.md` one line, `docs/process/session-log.md` one line, `packages/chess-core/fixtures/README.md` one row.

## Done means
- `uv run --package premove-chess pytest packages/chess-core-py -q -p no:cacheprovider` passes.
- ruff format, ruff check and mypy pass.

## Self-review (docs/process/review-checklist.md)
1. Scope: G5 detectors, Python part only. Pass. 2. Fixed decisions: pass. 3. Dependencies: none. Pass.
4. License: definitions cited, no code copied. Pass. 5. Security: no endpoints. Pass. 6. Tests first. Pass.
7. Done means: commands named. Pass. 8. Size: under 400. Pass.
9. No product change. Pass. 10. Plain language. Pass. 11. Docs. Pass.
