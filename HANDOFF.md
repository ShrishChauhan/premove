# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-01
- Task: Focus check-in PR 3. Plan: `plans/focus-check-in-pr-3-compiled-truffle-of-7c8e703d-5b1a-4e90-9dfd-268579cbce95.md`.
- Branch: feat/focus-check-in-web. PR #122 open, CI green (python, web, e2e, docker, lint, secrets).
- Status: done. Waits for Cowork diff review and merge. Plan status: done.

## Done
- `api/src/premove/focus/router.py`: `PUT /focus` declares its 200 body as `FocusSaved`. OpenAPI and client regenerated.
- `web/lib/focus/api.ts`: `getFocus`, `getCheckIn`, `saveFocus` (201 and 200 alike), `formatDay` (UTC, "Tue Dec 8").
- `web/lib/focus/check-in.ts`: `checkIn` reducer, `INITIAL`, `start(state, kind)`, `otherChoices`.
- `web/app/focus/page.tsx`, `focus-client.tsx` (`FocusClient`): propose, ask, confirmed, loading, signed-out, setup, error. Active line above the turn.
- `web/app/focus-link.tsx` (`FocusLink`): wraps "Today's session" in `web/app/page.tsx`. Due link above, active line below, `h-6` placeholder while loading.
- Tests: `web/lib/focus/api.test.ts`, `check-in.test.ts`, `web/app/focus/focus-client.test.tsx`, `web/app/focus-link.test.tsx`, `web/e2e/focus.spec.ts`.
- Docs: ARCHITECTURE rows, phase-d done line, design-notes line.

## In progress (exact stopping point)
- None. PR 3 complete. The Focus check-in row is done.

## Decisions made
- Shrish approved Decisions 1, 2 and 3 as recommended.
- Cowork note applied: link above "Today's session" only when due. Active focus shows under it.

## Open problems / failing tests
- No failing tests.
- Issues: docs/process/issues-log.md, 2026-12-01 Focus check-in PR 3, 4 lines (size over 400, API DB tests CI only).

## Tests
- `npm run test -w @premove/web`: 502 passed. Lint, typecheck, format:check clean.
- `api/tests/test_openapi_export.py`: 2 passed. API DB tests ran in CI only (under 1 GB free RAM). CI green on #122.

## Next step (first thing the next session does)
1. After Shrish merges #122: /pickup D7 `feat/transfer-recap` from main.
