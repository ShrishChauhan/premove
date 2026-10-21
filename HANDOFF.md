# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-10-22
- Task: Session C5b (board tags), plan plans/start-phase-c-session-jazzy-dusk.md
- Branch: feat/board-tags
- Status: done. PR #25 open (https://github.com/ShrishChauhan/premove/pull/25). CI green.

## Done
- `packages/chess-core/src/board-tags.ts`: `center` (open, closed, mixed), `hangingPieces`, `hangsPiece`, `missedCapture`, `splitObvious`. Constants `PIECE_VALUES`, `OPEN_CENTER_MAX_PAWNS = 2`, `CHECK_EVASION_MAX_MOVES = 2`.
- `Criticality` in `move-tags.ts` gains `"obvious"`. `criticality()` and `timeUse()` unchanged.
- `fixtures/board-tags.json`: 28 hand-checked cases, written before the code. One `timeUse` obvious case in `move-tags.json`. `test-fixtures.ts` exports `boardCases`.
- Docs: `docs/how-to/add-a-tag.md` (new), glossary, chess-core READMEs, phase-c-decisions (C5b result), coaching-and-curriculum, design-notes.
- Review change 1 applied (check evasion obvious only with at most 2 legal moves). Review change 2 applied (Cowork answers in issues-log).

## In progress (exact stopping point)
- None.

## Decisions made (also logged in docs/product/design-notes.md if they change a plan)
- 1 A (open, closed, mixed), 2 A (only legal capture), 3 A (attacked and undefended or attacked by a cheaper piece, pins ignored), 4 A (`splitObvious` refines gap-only `criticality`).

## Files changed
- Created: `packages/chess-core/src/board-tags{,.test}.ts`, `fixtures/board-tags.json`, `docs/how-to/add-a-tag.md`, the plan file.
- Changed: chess-core `move-tags.ts`, `index.ts`, `test-fixtures.ts`, `fixtures/move-tags.json`, `README.md`, `fixtures/README.md`. Docs: glossary, phase-c-decisions, coaching-and-curriculum, design-notes, issues-log, session-log. CLAUDE.md lesson.

## Open problems / failing tests
- No failing tests. chess-core Vitest 133 passed. Web Vitest 35 passed. `npm run typecheck --workspaces` exit 0. Lint, Prettier, pre-commit clean.
- Issues logged: diff 445 lines with the plan file (code about 230), docs/README.md change not needed.
- Known v1 limits: pins ignored in `hangingPieces`. `hangsPiece` flags old hanging pieces and even trades. C6 counts motifs only on inaccuracies or worse.
- Still open from C5: criticality bar. C6 measures a noise floor first.

## Next step (first thing the next session does)
1. Cowork reviews PR #25. Shrish merges with Squash and merge.
2. Plan C6 (report math): noise floor, criticality fix, then cards.
