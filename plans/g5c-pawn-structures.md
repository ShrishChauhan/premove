# Plan: G5c, pawn structure classes

- Status: built 2026-12-11. PR open, waits for review.
- Session: G5c (Phase G). G5 split: G5a Python detectors and fixtures, G5b the TypeScript port, G5c pawn structure classes, G5d STS agreement and 50 hand-labeled positions.
- Branch: `feat/pawn-structures`
- Date: 2026-12-11

## Goal
- Row G5: pawn structure classes in chess-core, both ports, shared fixtures.
- Classify from pawns only. Each class names the side that holds it. Board only, no engine.

## Design (`structures.py` and `structures.ts`, new)
- One function, `structures(board)` in Python and `structures(fen)` in TypeScript.
- It returns sorted `Structure` items: `kind` and `color`. Sort by kind, then White first.
- The field is `kind`, not `name`. The fixture coverage test reads every `name` as a case name.
- Each class is one pattern, written from White's side. Black uses the same pattern with ranks flipped.
- A pattern lists own pawn squares, enemy pawn squares, and files with no own or no enemy pawn.
- A square entry may list alternatives, such as e2 or e3.
- Definitions follow the Wikipedia "Pawn structure" diagrams and the Chessprogramming wiki "Hanging Pawns" page. The module docstring cites them.

Classes, as White holds them:
1. `iqp`: own pawn on d4 or d5, no own pawn on the c or e file.
2. `hanging-pawns`: own pawns on c4 and d4, no own pawn on the b or e file, no enemy pawn on the c or d file.
3. `carlsbad`: own d4 and e2 or e3, no own c-pawn. Enemy d5 and c6 or c7, no enemy e-pawn.
4. `maroczy`: own c4 and e4, no own d-pawn, no enemy c-pawn. The Hedgehog counts.
5. `stonewall`: own d4, e3 and f4.
6. `french-chain`: own d4 and e5 against enemy d5 and e6.
7. `kings-indian-chain`: own d5 and e4 against enemy d6 and e5.
8. `benoni`: own d5 and e4 against enemy c5 and d6, no enemy e-pawn.
9. `caro-slav`: own c3 and e3, no own d-pawn, enemy d5. Black holds it in real games.

- Left out: open and closed centre. `board_tags.center` already classifies them.
- Later, if wanted: Panov, Scheveningen, Dragon, Boleslavsky hole and wall, Closed Sicilian, Botvinnik.

## Fixtures (`packages/chess-core/fixtures/structures.json`, new)
- Hand-built FENs with a `note` and the expected `structures` list.
- Near misses: IQP on d3, IQP with an e-pawn, hanging pawns on different ranks, Carlsbad with an enemy e-pawn, the Boleslavsky wall, a Stonewall with f2, the main French before e5, the Czech Benoni, a Caro with White d3.

## Steps (tests first)
1. The fixture file and `packages/chess-core-py/tests/test_structures.py`: one test per case, and a colour-mirror test.
2. Add `test_structures` and the file to `test_fixture_coverage.py`.
3. `packages/chess-core/src/structures.test.ts` reads the same file, with the mirror test.
4. The two modules, then the `index.ts` export. Python is not re-exported from `__init__`, like `concepts`.

## Size
- About 90 lines of Python, 90 of TypeScript, 120 of tests. The fixture file is extra.

## Dependencies
- None. python-chess and chess.js only.

## Docs
- `packages/chess-core/fixtures/README.md` one row.
- `docs/product/design-notes.md` one line, `docs/process/session-log.md` one line.

## Done means
- `uv run --package premove-chess pytest packages/chess-core-py -q -p no:cacheprovider` passes.
- ruff format, ruff check and mypy pass.
- In `packages/chess-core`: `npm run test`, `npm run typecheck`, `npm run lint` and `npm run format:check` pass.

## Self-review (docs/process/review-checklist.md)
1. Scope: G5 structure classes only. No coach files. Pass. 2. Fixed decisions: pass. 3. Dependencies: none. Pass.
4. License: definitions cited, no code copied. Pass. 5. Security: no endpoints. Pass. 6. Tests first. Pass.
7. Done means: commands named. Pass. 8. Size: under 400. Pass.
9. No product change, no web use yet. Pass. 10. Plain language. Pass. 11. Docs. Pass.
