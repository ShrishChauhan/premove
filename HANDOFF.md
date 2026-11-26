# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-11-26
- Task: D5 part 3c of 3a/3b/3c. Plan plans/d5-part-3-feat-session-player-synthetic-nest-of-74e764fb-8a46-4340-bb26-80590382f3e1.md
- Branch: feat/session-player-item (PR #90, base main)
- Status: 3c done. CI green on #90. D5 part 3 complete after merge.

## Done
- `web/lib/session/engine.ts`: `itemEngine`, `ITEM_LIMIT`, `ITEM_LINES`, types `ItemEngine`, `Timing`, `SearchKind`. One queue, memo per FEN, threat on demand, `threatAfter`.
- `web/app/session/item-player.tsx`: `ItemPlayer`. Effects per phase, `threat-searched` dispatch, `onDone` once.
- `web/app/lab/session/page.tsx`, `lab-session-client.tsx`: six fixtures, Play, Measure (fresh adapter per fixture).
- `web/next.config.ts`: dev-only `allowedDevOrigins: ["192.168.*.*"]` for the Wi-Fi phone check.
- Docs: phase-d rules 1 to 4, engine owner (`engine.quit()` on session page unmount), phone numbers. ARCHITECTURE rows.

## In progress (exact stopping point)
- None. PR #90 waits on Cowork review.

## Decisions made
- Plan decision 5 changed: phone check over home Wi-Fi, not USB. Laptop Chrome policy blocks `chrome://inspect`. Samsung USB debugging would not authorise.
- Phone medians (Galaxy F55): item 421 ms, threat 421 ms, after-move 426 ms. All pass. No prefetch needed for speed.
- `searchThreat` reuses the item search memo for the real eval. In check: no search.
- `searchAfter` runs no search when the move leaves no legal reply.

## Open problems / failing tests
- No failing tests.
- Issues: docs/process/issues-log.md, 2026-11-26, 4 lines.

## Tests
- `npm run test -w @premove/web`: 25 files, 231 passed (17 new: engine 9, item-player 8).
- typecheck, lint, format:check in web: clean. CI on #90: all jobs pass.

## Next step (first thing the next session does)
1. Cowork reviews `git diff main...feat/session-player-item`. Shrish merges #90 with tools/merge-pr.ps1.
2. Remove the firewall rule "Premove dev 3000 (LAN)" if still there.
3. Then D5 part 4: `/session` page, API calls, end screen. The page owns `startEngine` and calls `quit()` on unmount.
