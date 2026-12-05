# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-05
- Task: CC3, guest report for Chess.com usernames. Plan: `plans/pasted-content-id-cf01-pickup-graceful-scone-of-9b962993-28fe-41ad-9729-401a5ca7a19e.md`.
- Branch: feat/chesscom-guest-report. PR #137 open, CI green.
- Status: done. Waits for Cowork diff review and merge.

## Done
- API `profile/router.py`: `GuestReport.provider` (default lichess). `GameId` takes a Lichess id or lowercase uuid. `_game_ids_fit_the_site` validator. No link on the site: 409 "No linked account for this site". Other name: 422 "The report is for another player". Report stored as sent.
- `sessions/guest.py`: `_stored_games` keyed by (provider, game id). `games/imports.py`: `upload_chesscom_games` calls `convert_guest_uploads`.
- `test_no_lichess.py`: Google-only guest upload expects 409. API client regenerated.
- Web: `fetchChesscomGames` in `lib/chesscom/games.ts`. `ReportError` `site-error`. `reportKey(username, provider)`, `providerOf`, optional `provider` on `SavedReport` and `GuestRecord`. `shouldRebuild(record, username, provider)`. `uploadGuest` sends the site, 409 gives `waiting`.
- `app/report/report-client.tsx`: site radio, `?site=`. A saved full Chess.com report shows with no request, also on Analyze. `app/report-links.tsx` on the signed-out landing page. `GuestSignIn({site})` Chess.com line. `guest-upload.tsx` waiting messages.
- E2E: `web/e2e/chesscom-guest.spec.ts`, shared `web/e2e/chesscom-api.ts` with `mockChesscom`, `archiveGame`, `linkOnAccountPage`.
- Docs: F11 line, glossary Guest upload, privacy guest paragraph, chesscom-design item 3 built, design-notes line.

## In progress (exact stopping point)
- None.

## Decisions made
- Decisions 1 to 3 as recommended. `runReport` signature unchanged: the injected fetch picks the site.
- The e2e spec marks the guest session finished in IndexedDB with skipped attempts. guest-session.spec.ts covers play.

## Open problems / failing tests
- No failing tests.
- Issues: docs/process/issues-log.md, 2026-12-05 chesscom-guest-report, 4 lines.

## Tests
- Local: ruff, mypy, eslint, tsc, format:check clean. pytest api/tests 984 passed. Web vitest 606 passed.
- CI on #137 green: python, web, e2e, docker, lint, secrets.

## Next step (first thing the next session does)
1. Cowork reviews `git diff main...feat/chesscom-guest-report`.
2. Shrish merges #137 with tools/merge-pr.ps1. Then CC4 (link both sites) after the soft launch.
