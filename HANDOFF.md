# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-11-24
- Task: D5 part 2 of 4, session player logic. Plan plans/pasted-content-id-1423-pickup-mutable-thacker-of-cf0a6652-2494-4966-a757-5be4bbcb8bad.md
- Branch: feat/session-player-logic (PR #85, base main), feat/session-player-logic-2b (PR #86, base feat/session-player-logic)
- Status: done. Split at why.ts by Shrish's choice (diff passed 800 lines). CI pending at handoff.

## Done
- #85 `web/lib/session/`: `position.ts` (`toFen`, `sideToMove`, `moverView`, `playUci`, `seededOrder`), `null-move.ts` (`nullMoveFen`, `findThreat`, `THREAT_CP = 200`), `judge.ts` (`isOwnGameCorrect`, `isPuzzleMoveCorrect`), `line.ts` (`startPuzzle`, `playPuzzleMove`, `toSan`, `numberedLine`, `refutationSteps`), `hints.ts` (`isForcing`, `hint1` to `hint3`). Tests beside each.
- #86: `why.ts` (`lineFacts`, `positionFacts`, `whyCheck`), `choices.ts` (`blunderChoices`, takes role), `focus.ts` (`nextGameFocus`, `FOCUS`). Tests beside each.
- Review changes applied: close item never drops. `findThreat` handles mates before cp. Risks bullet removed from the plan.
- Docs: phase-d-decisions "Session player (D5)" (threat, why facts, drop, `time_ms = 0` drop rule), ARCHITECTURE `web/lib/session/` row, design-notes Nov 24 line.

## In progress (exact stopping point)
- None. PRs #85 and #86 wait on CI and Cowork review.

## Decisions made
- Shrish chose the plan's split: 2a up to hints, 2b why, choices, focus.
- `PuzzleState` holds `solution`, so `playPuzzleMove(state, uci)` needs no extra argument.
- Material fact is the mover's balance (mover minus opponent), kings left out.
- `isOwnGameCorrect` takes `after` as an `Eval` and returns `correct`, `wrong` or `needs-engine`.

## Open problems / failing tests
- No failing tests.
- Issues: docs/process/issues-log.md, 2026-11-24 D5 part 2, 5 lines (promotion counts as material, close item with 1 choice, stacked PR merge order, `_rated_attempts` cost, split).

## Tests
- `npm run test -w @premove/web` on the 2b branch: 19 files, 163 passed. On 2a: 141 passed.
- `npm run typecheck`, `eslint`, `prettier --check` in web: clean on both branches.

## Next step (first thing the next session does)
1. Confirm CI on #85 and #86. Cowork reviews #85, then #86 (`git diff feat/session-player-logic...feat/session-player-logic-2b`). Shrish merges #85 first, then retargets #86 to main.
2. D5 part 3 (board, reducer, engine wiring): /pickup from the D5 split plan.
