# Plan: G2a3, relations in TypeScript with shared fixtures

- Status: done. Built on 2026-12-09.
- Session: G2a3 (Phase G), last part of G2a. G2a2 (#159) is merged.
- Branch: `feat/relations-ts`
- Date: 2026-12-09

## Goal
- The design puts the relation map in chess-core TS too (section 3.2), so the browser can run it for G2c probes and later chat.
- One fixture file holds expected relations. The Python and TS suites both assert it (parity, as chess-core does today).

## Steps (in order, with file paths)
1. `packages/chess-core/fixtures/relations.json` (new): about 25 cases from the G1a and G2a1 tests. Each case has a FEN, an optional move, and the expected output of every relation function, squares as names, colors as `w`/`b`. Written once from the Python port, then checked by hand against the Python tests.
2. `packages/chess-core-py/tests/test_relations_fixtures.py` (new): the Python port matches every case.
3. Tests first, `packages/chess-core/src/relations.test.ts`: the TS port matches every case. Plus the claim-5 pinned-pawn case by name.
4. `packages/chess-core/src/relations.ts` (new): `see`, `win`, `hanging`, `threatened`, `pins`, `discovered`, `forks`, `skewers`, `batteries`, `soleDefenders`, `overloaded`, `blocks`. chess.js gives legal moves. Attack sets, lines and pin rays are small helpers in the module, since chess.js has no attacks-from. Exported from `src/index.ts`.
5. Checks: `npm run test -w packages/chess-core`, typecheck, lint, format. Docs, handoff, PR, merge.

## Files
- New: `relations.json`, `relations.ts`, `relations.test.ts`, `test_relations_fixtures.py`, this plan.
- Change: `packages/chess-core/src/index.ts`, `packages/chess-core/README.md` (entry points).
- Docs: design-notes line, HANDOFF.md, session log.

## Done means
- TS and Python suites pass on the same fixture file. ruff, mypy, tsc, eslint and prettier clean.

## Size
- About 330 lines of TS. Tests and JSON on top.

## Dependencies
- None. chess.js is already a dependency.

## Self-review (docs/process/review-checklist.md)
1. Scope: G2a TS part only. Pass. 2. Fixed decisions: pass. 3. Dependencies: none. Pass.
4. License: own code, no lila or chessground. Pass. 5. Security: no endpoint. Pass.
6. Tests: shared fixtures first. Pass. 7. Done means: listed. Pass.
8. Size: about 330 plus tests. Pass. 9. No speculative code: the TS port is the row's requirement. Pass.
10. Plain language: same definitions as Python. Pass. 11. Docs: listed. Pass.
