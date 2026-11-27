# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-11-27
- Task: D5 guest part 2 of 3. Plan plans/d5-guest-per-docs-product-phas-wiggly-snail-of-ac0f2501-cabc-49c2-895b-bcebc220d6a9.md
- Branch: feat/session-player-guest-play (PR #94, base main)
- Status: part 2 done. CI was running at handoff. Waits on Cowork review.

## Done
- Commit 3e64506: `web/app/session/session-run.tsx` (`SessionRun`) takes the play part of `SessionClient`. No behavior change. The old 14 session-client tests passed unchanged.
- `web/lib/session/guest-store.ts`: `newGuestRecord`, `withAttempt`, `withStatus`, `shouldRebuild`, `newClientId`, `guestCalls`, `isGuestRecord`, `loadGuest`, `saveGuest`. Store `guest`, key `current`.
- `web/lib/report/store.ts`: `openDb` and `request` exported. DB version 2 creates the missing stores.
- `web/lib/report/run-report.ts`: the done state carries `guestMoves`.
- `web/app/report/report-client.tsx`: `saveSession` runs `withGuestClose(planGuest(moves, 10))` and saves when `shouldRebuild`. Shows the "Play your first session" link.
- `SessionClient`: on 401 it reads `loadGuest()`. Plays it with `signedIn={false}`, shows "First session done", or shows sign-in plus "Get your report".
- E2E: `web/e2e/guest-session.spec.ts` (new), link check in `report-flow.spec.ts`.
- Docs: phase-d "Part 2" block, ARCHITECTURE rows, design-notes line.

## In progress (exact stopping point)
- None. Part 2 steps 9 to 16 done. Part 3 starts at step 17 after #94 merges.

## Decisions made
- `withAttempt(record, body)` finds the item in the record.
- Guest items are `TodayItem` plus `game_id` and `ply`. Attempts add kind, role, game_id, ply, epd, solution_uci.

## Open problems / failing tests
- No failing tests. Playwright not run locally. CI e2e on #94 was pending.
- Issues: docs/process/issues-log.md, 2026-11-27 D5 guest part 2, 4 lines.

## Tests
- `npx vitest run lib/session app/session lib/report`: 22 files, 230 passed.
- web typecheck, lint, format:check: clean.

## Next step (first thing the next session does)
1. Check CI on #94. Cowork reviews `git diff main...feat/session-player-guest-play`. Shrish merges.
2. /pickup D5 guest part 3 (`feat/session-player-guest-upload`). The upload reads `record.attempts` as stored. `role` accepts `close`.
