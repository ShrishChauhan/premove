# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-11-26
- Task: D5 part 4a of 4a/4b. Plan plans/pasted-content-id-6f99-pickup-zazzy-deer-of-f69446db-f449-4f7b-9d14-e29da003b819.md
- Branch: feat/session-player-sync (PR #91, base main)
- Status: 4a done. CI running on #91 at handoff. 4b not started.

## Done
- `web/lib/session/api.ts`: `fetchToday`, `startSession`, `saveAttempt`, `completeSession`. Types `TodaySession`, `AttemptBody`, `TodayResult`, `CallOutcome`.
- `web/lib/session/sync.ts`: `createSync`, `RETRY_DELAYS_MS`, types `SyncState`, `SyncCalls`, `Sync`. Serial queue, retry 1/2/4 s, pause as `failed`, stop on `signed-out`/`refused`.
- Lesson fix in CLAUDE.md. Plan file committed in the first commit.
- Docs: phase-d "Progress sync (part 4a)", ARCHITECTURE `web/lib/session/` row, issues-log replay line, design-notes line.

## In progress (exact stopping point)
- None. PR #91 waits on CI and Cowork review.

## Decisions made
- Cowork accepted: replay from item 1, pause after retries with Retry, leave the old issues-log line, split 4a then 4b.
- `SyncCalls` take the session id already bound. The 4b page binds them.

## Open problems / failing tests
- No failing tests.
- Issues: docs/process/issues-log.md, 2026-11-26 D5 part 4a, 2 lines.

## Tests
- `npm run test -w @premove/web`: 27 files, 255 passed (24 new: api 15, sync 9).
- typecheck, lint, format:check in web: clean.

## Next step (first thing the next session does)
1. Confirm CI green on #91. Cowork reviews `git diff main...feat/session-player-sync`. Shrish merges #91.
2. Then D5 part 4b on `feat/session-player-screen` from main, plan steps 4b 1 to 12.
3. 4b must apply Cowork required change 1: which-blunder fixture that hangs the queen (no f2f3), own-game items play only the stored move, run the spec with `--repeat-each=3` and record it in the PR body.
