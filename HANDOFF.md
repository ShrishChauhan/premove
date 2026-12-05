# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-05
- Task: Chess.com onboarding part 2, PR 2c (web link and browser import). Plan: `plans/pasted-content-id-6552-pickup-kind-parasol-of-bb987887-862d-40ca-9043-48740acb8e5d.md`.
- Branch: feat/chesscom-import-web. PR #135 open, CI green.
- Status: PR 2c built except step 8 (E2E spec). Waits for Cowork diff review and merge.

## Done
- `web/lib/chesscom/games.ts`: `playerExists`, `fetchArchiveLines` (serial, newest first, stops at `max`, `since` month, `MAX_ARCHIVES` 24).
- `web/lib/import/api.ts`: `site` option on `fetchImportPlan`, `uploadLines`. `run-import.ts`: `browserImport(signal, {fetch, baseUrl})` runs Lichess then Chess.com, plan first. Test: a 429 plan makes no Chess.com request.
- `web/lib/analysis/run-pending.ts`: `parse(pending)` picks `parseChesscomGame` for `chesscom`.
- `web/lib/auth/linked.ts`: `getLinkedAccounts`, `linkChesscom`, `CHESSCOM_NAME`.
- `web/app/account/linked-accounts.tsx`: link form, change confirm, Lichess view. Wired in `account-view.tsx`, `page.tsx`.
- Home `app/page.tsx`: "Link your Chess.com username" prompt. Session empty text drops "on Lichess".
- `web/lib/chesscom/copy.ts` `NOT_AFFILIATED`, `copy.test.ts` scan. Privacy page uses it.
- Docs: ARCHITECTURE import rows, glossary "Rating map". Issues log closed the 2026-11-30 billing line.

## In progress (exact stopping point)
- Plan 2c step 8 not built: `web/e2e/chesscom-import.spec.ts`. Stop condition hit: e2e signs in only via fake Lichess. Google URLs are constants in `api/src/premove/auth/google.py`.

## Decisions made
- A failed archive fails the whole Chess.com read. No partial upload.
- New helper file `web/lib/auth/linked.ts` (not in plan list).

## Open problems / failing tests
- No failing tests.
- Issues: docs/process/issues-log.md, 2026-12-05 chesscom-import-web, 5 lines. E2E route needs a Cowork decision.

## Tests
- `npm run test -w web -- --run`: 585 passed. Typecheck, lint, format:check clean.
- CI on #135 green, e2e included (session.spec.ts updated for the second plan call).

## Next step (first thing the next session does)
1. Cowork reviews `git diff main...feat/chesscom-import-web` and picks the E2E route (fake Google, or skip until part 3).
2. Shrish merges #135 with tools/merge-pr.ps1. Then the E2E follow-up or CC3.
