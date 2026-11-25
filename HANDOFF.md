# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-11-25
- Task: D5 part 3b of 3a/3b/3c. Plan plans/d5-part-3-feat-session-player-synthetic-nest-of-74e764fb-8a46-4340-bb26-80590382f3e1.md
- Branch: feat/session-player-reducer (PR #89, base main)
- Status: 3b done. CI pending at handoff. 3c not started.

## Done
- Commit 1 (`c415758`): plan Decision 5 recorded. Android phone, USB port forwarding.
- `web/lib/session/player.test.ts` first: 25 cases, both `threat-searched` paths included.
- `web/lib/session/player.ts`: `initPlayer`, `playerReducer`, `hintText`, `attemptResult`, types `ItemSearch`, `Mode`, `Phase`, `PlayerState`, `PlayerAction`, `AttemptResult`.
- Docs: phase-d rules 5 to 14, ARCHITECTURE `web/lib/session/` row, issues-log line 263 fixed (rule 7).

## In progress (exact stopping point)
- None. PR #89 waits on CI and Cowork review.

## Decisions made
- Threat result is stored with its FEN. Hint 1 waits again on each new puzzle position.
- Close item: a wrong move sets hint 1. Retry then enters `threat-pending` before hint 1 shows.
- `threat-searched` sets `hintsUsed` to at least 1, so the close path never counts twice.
- Why check uses `criticality(startFen, lines) === "critical"` after a correct solve, never in pick mode.
- Own item with no target and no lines ends dropped (guard, not expected in real data).

## Open problems / failing tests
- No failing tests.
- Issues: docs/process/issues-log.md, 2026-11-25, 1 line (3b size over estimate).

## Tests
- `npm run test -w @premove/web`: 23 files, 212 passed (25 new).
- typecheck, lint, format:check in web: clean.

## Next step (first thing the next session does)
1. Confirm CI on #89. Cowork reviews `git diff main...feat/session-player-reducer`. Shrish merges with tools/merge-pr.ps1.
2. After the merge: 3c on feat/session-player-item from main (plan "3c" steps: engine adapter, `ItemPlayer`, `/lab/session`).
3. Phone check in 3c: Android, `chrome://inspect` port forwarding 3000.
