# Plan: G5b, concept presence detectors in TypeScript

- Status: built 2026-12-11. PR open, waits for review.
- Session: G5b (Phase G). G5 split: G5a Python detectors and fixtures, G5b the TypeScript port, G5c pawn structure classes, G5d STS agreement and 50 hand-labeled positions.
- Branch: `feat/concepts-ts`
- Date: 2026-12-11

## Goal
- Row G5: presence detectors for positional concepts in chess-core, both ports, shared fixtures.
- This part: port the 11 detectors of `concepts.py` to `packages/chess-core`, the way G2a3 ported relations.
- Both ports pass `fixtures/concepts.json`. Board only, no engine.

## Design (`packages/chess-core/src/concepts.ts`, new)
- Same 11 detectors and definitions as `concepts.py`. The header comment points to the Python module and its wiki citations.
- Each detector takes a FEN and reads the board with chess.js, like `relations.ts`.
- Output shapes match the fixture: square names, `w` or `b`, file letters, piece letters or `null`.
- Lists sort by the python-chess square index (a1 is 0, h8 is 63), so both ports give the same order.
- Names: `isolatedPawns`, `doubledPawns`, `passedPawns`, `backwardPawns`, `openFiles`, `halfOpenFiles`, `holes`, `outposts`, `bishopPair`, `rooksOnSeventh`, `rooksOnOpenFiles`.
- Types: `Pawn`, `HalfOpenFile`, `Hole`, `Outpost`, `Rook`, `RookFile`, as in Python.
- Pawn attacks come from pawn geometry, not legal moves. This matches python-chess `attackers`.
- Exported from `src/index.ts`.

## Steps (tests first)
1. `packages/chess-core/src/concepts.test.ts`: one test per fixture case. Each checks every detector the case lists, with exact equality.
2. A colour-mirror test runs every case on the mirrored FEN. Ranks flip, colours swap, files stay. `relations.test.ts` has no mirror test, so this one is new for TypeScript.
3. The three extra Python tests: sort order, a rook on an outpost, an enemy knight on an outpost.
4. The module, then the exports.

## Size
- About 200 lines of TypeScript plus about 120 lines of tests.

## Dependencies
- None. chess.js only, already a dependency.

## Docs
- `packages/chess-core/fixtures/README.md`: the `concepts.json` row names both ports.
- `docs/product/design-notes.md` one line, `docs/process/session-log.md` one line.

## Done means
- In `packages/chess-core`: `npm run test`, `npm run typecheck`, `npm run lint` and `npm run format:check` pass.
- Every `concepts.json` case and its mirror pass.

## Self-review (docs/process/review-checklist.md)
1. Scope: G5 detectors, TypeScript part only. No coach files. Pass. 2. Fixed decisions: pass. 3. Dependencies: none. Pass.
4. License: a port of our own Python, no code copied. Pass. 5. Security: no endpoints. Pass. 6. Tests first. Pass.
7. Done means: commands named. Pass. 8. Size: under 400. Pass.
9. No product change, no web use yet. Pass. 10. Plain language. Pass. 11. Docs. Pass.
