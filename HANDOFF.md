# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-11-27
- Task: D5 guest part 3 of 3. Plan plans/d5-guest-per-docs-product-phas-wiggly-snail-of-ac0f2501-cabc-49c2-895b-bcebc220d6a9.md
- Branch: feat/session-player-guest-upload (PR #95, base main)
- Status: part 3 done (steps 17 to 24). CI was running at handoff. Waits on Cowork review.

## Done
- `api/src/premove/sessions/schemas.py`: `check_unaided(correct, skipped, hints_used)`. `AttemptBody` calls it.
- `api/src/premove/profile/router.py` `GuestAttempt`: adds `kind` (four own-game kinds), `role` (warm_up, core, close), `game_id` (8 letters and digits), `ply` >= 1, `skipped`. Caps `time_ms` at `MAX_ITEM_MS`. Calls `check_unaided`.
- `api/tests/test_guest_upload.py`: 6 new tests from the plan, 3 new invalid cases (stretch role, short game id, ply 0).
- Regenerated `packages/api-client/openapi.json` and `src/schema.d.ts`.
- `web/lib/session/guest-upload.ts` `uploadGuest(record, report)`: drops `item_id`, maps 201/200 to done, 422 refused, 401 signed-out, else error.
- `web/app/guest-upload.tsx` `GuestUpload` in the signed-in branch of `web/app/page.tsx`. Saves done or refused. Other outcomes retry next open.
- E2E: `web/e2e/guest-upload.spec.ts` (new). Random client id per run.
- Docs: phase-d "Part 3" block, schema-v1 `guest_uploads`, ARCHITECTURE row, design-notes line.

## In progress (exact stopping point)
- None. D5 guest is complete once #95 merges.

## Decisions made
- The browser item id is not uploaded. `extra="forbid"` stays on `GuestAttempt`.
- `GuestUpload` also shows an error line. The plan named only done and refused lines.

## Open problems / failing tests
- No known failing tests. The API pytest run did not happen locally: Claude desktop app open, about 1 GB free RAM. CI runs it.
- Playwright not run locally. CI e2e on #95 was pending.
- Issues: docs/process/issues-log.md, 2026-11-27 D5 guest part 3, 3 lines.

## Tests
- `npx vitest run lib/session app/session app/guest-upload app/page lib/report`: 25 files, 244 passed.
- API: ruff and mypy clean. GuestAttempt rules checked in Python without a database.
- web typecheck, lint, format:check: clean.

## Next step (first thing the next session does)
1. Check CI on #95, mainly python and e2e. Cowork reviews `git diff main...feat/session-player-guest-upload`. Shrish merges.
2. /pickup the next row in docs/product/phase-d-decisions.md (D6).
