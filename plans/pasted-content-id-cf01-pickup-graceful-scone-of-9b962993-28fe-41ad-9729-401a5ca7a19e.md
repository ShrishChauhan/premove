# Chess.com onboarding part 3 (CC3): the guest report for Chess.com usernames

- Status: done. PR #137, CI green.
- Session: 2026-12-05, after #136 merged (checked: `gh pr view 136` shows MERGED, 08:42 UTC).
- Task: CC3, build order item 3 in `docs/product/chesscom-design.md` section 8. Outline: "Outline: part 3" in `plans/chess-com-onboarding-part-1-velvety-conway-of-69f7f1ff-25e8-407a-a685-41931840cdbb.md`.
- Branch: `feat/chesscom-guest-report`, from main.
- Date: 2026-12-05

## Context
A Lichess guest can type a username on `/report`, get a report and play a first session, then sign in and keep both. A Chess.com player cannot. The report only fetches from Lichess. The guest record has no provider. `POST /guest-upload` compares only against the Lichess link. A Google user with no Lichess link gets "refused" at once, and the record stays refused forever. CC3 closes that gap, so a Chess.com guest who signs in with Google and links the same name keeps the report and the first session.

## Goal
- `/report` has a site choice: Lichess or Chess.com. The landing page offers the guest report for both sites.
- `runReport` takes a provider. Chess.com uses the existing fetcher (`fetchArchiveLines`) and parser (`parseChesscomGame`).
- The guest report and guest record are keyed by provider and username.
- `POST /guest-upload` checks the report against the user's linked account for that provider. No link yet means "wait", not "refused".
- Chess.com game ids pass the attempt check. Conversion finds Chess.com games. The Chess.com import converts waiting guest uploads, as the Lichess import does.
- The not-affiliated line appears wherever Chess.com is named. `copy.test.ts` enforces it.
- One Playwright spec: Chess.com guest report, first session, Google sign-in, link, upload kept.

## What exists (reuse, do not rebuild)
- `web/lib/chesscom/games.ts`: `fetchArchiveLines(username, {max, signal}, fetch)` returns raw JSON lines, newest first. Errors use `FetchError` from `web/lib/lichess/games.ts`.
- `packages/chess-core/src/chesscom.ts`: `parseChesscomGame(raw)` returns the same `Game` as the Lichess parser, with `provider: "chesscom"` and `id = uuid`.
- `web/lib/report/run-report.ts`: `runReport(username, deps)`. `deps.fetchGames` already injects the fetch, so the engine pool and `buildReport` stay unchanged.
- `web/lib/chesscom/copy.ts`: `NOT_AFFILIATED`. `copy.test.ts` fails any `app/**/*.tsx` that names Chess.com without importing it.
- `api/src/premove/games/imports.py`: `CHESSCOM`, `SITE_NAMES`. `upload_lines` calls `convert_guest_uploads`. `upload_chesscom_games` does not.
- `web/e2e/chesscom-import.spec.ts`: `mockChesscom(page)` and `archiveGame(uuid)` mock the PubAPI with `page.route`. `fake-google.mjs` signs in with the `fake_google_sub` cookie.

## Design
### Web: site choice and report
- `/report?site=chesscom&user=<name>`. A missing or unknown `site` means Lichess, so old links and saved URLs still work.
- `report-client.tsx`: a two-option radio group, "Lichess" and "Chess.com", above the username box. The label reads "Lichess username" or "Chess.com username". With Chess.com picked, the form shows `NOT_AFFILIATED`.
- Landing page, signed out: one line under the sign-in form. "Try a free report first:" with two links, `/report?site=lichess` and `/report?site=chesscom`, plus `NOT_AFFILIATED`. Today no page links a guest to `/report` at all.
- `runReport(provider, username, deps)`. The provider picks the status text and the `userColor` match only. `fetchGames` stays injected.
- `ReportError`: `"lichess-error"` becomes `"site-error"`. `MESSAGES` turn into a function of the site name, for example "Chess.com has no player with that username."
- New `fetchChesscomGames(username, {max, signal}, fetch)` in `web/lib/chesscom/games.ts`. It calls `fetchArchiveLines`, then `JSON.parse` and `parseChesscomGame` per line, and returns the same `FetchResult` as Lichess. Skipped games count in `skipped`. `max` is 50, as for Lichess.
- `userColor` matches `players.*.userId`, which the Chess.com parser lowercases. Check this with a test before changing anything.

### Web: device storage
- `reportKey(provider, username)`: Lichess keeps the bare lowercase name, so saved Lichess reports survive. Chess.com uses `chesscom:<lowercase name>`. No IndexedDB version bump, since keys are plain strings.
- `SavedReport` gains `provider`. A record without it reads as Lichess.
- `GuestRecord` gains `provider`. The store keeps one slot (`"current"`), because a device holds one guest session at a time. Its identity is now (provider, username). `shouldRebuild(record, provider, username)` compares both. `isGuestRecord` accepts a version 1 record with no provider as Lichess. No migration step.

### Web: guest upload after sign-in
- `uploadGuest` sends `report.provider` (from the record). It gains a fourth outcome, `"waiting"`: a 409 with detail "No linked account for this site". The record stays `pending`.
- `guest-upload.tsx` shows, for `waiting`: "Link your Chess.com username on the Account page to keep your report." For Lichess: "Sign in with Lichess to keep your report."
- `refused` stays for a different name on the same site. The 422 detail becomes "The report is for another player", in the API and `MISMATCH_DETAIL` together.
- `GuestSignIn` (session end screen) takes the provider. For Chess.com it adds one line: "Chess.com players: sign in with Google, then link your username." and `NOT_AFFILIATED`.

### API
- `profile/router.py`:
  - `GuestReport` gains `provider: Literal["lichess", "chesscom"] = "lichess"`. Old clients keep working.
  - `GuestAttempt.game_id` accepts a Lichess id (`^[A-Za-z0-9]{8}$`) or a Chess.com uuid (lowercase 8-4-4-4-12 hex). A model validator on `GuestUploadIn` checks that every attempt's id fits the report's provider.
  - The check reads the user's `linked_accounts` row for `report.provider`. No row: 409 "No linked account for this site", nothing stored. Name differs (compared on `provider_user_id` for Chess.com, lowercase username for Lichess): 422 "The report is for another player". Same name: store and convert, as today.
- `sessions/guest.py`: `_stored_games` keys by (provider, provider game id). Each upload's provider comes from `report->>'provider'`, default Lichess. Lichess ids and uuids cannot collide, but keying by provider keeps the rule explicit.
- `games/imports.py`: `upload_chesscom_games` calls `convert_guest_uploads` after `_upload`, like `upload_lines`. Without it, a Chess.com guest session converts only if the import landed before the guest upload.
- Regenerate `packages/api-client` (openapi.json, schema.d.ts).

### Order of events for the target user
1. Guest picks Chess.com, gets a report, plays the first session. Both stay on the device.
2. Signs in with Google. Home shows `GuestUpload`: 409, record stays pending, message says to link.
3. Links the same name on `/account`. Returns home. `GuestUpload` retries: 201, stored. The browser import runs. Its upload converts the guest attempts into a completed session.

## PR size and split
Measured from #131 to #136: API PRs had 300 to 500 `api/src` lines with tests at 1.1 to 1.6 times the source. Web PRs (#132, #135) had 100 to 450 source lines. The client regeneration adds 20 to 200 generated lines.

| Area | Source lines (est.) | Test lines (est.) |
|---|---|---|
| API: router, guest.py, imports.py | about 80 | about 160 |
| Web: fetcher, runReport, stores, upload, report page, landing, session end | about 240 | about 260 |
| E2E spec | | about 130 |
| Total | about 320 | about 550, plus generated client |

About 320 source lines, so one PR. If the API part grows past 150 lines, split before the web work: 3a API from main, 3b web after 3a merges.

## Steps (in order, with file paths)
1. `git switch main && git pull && git switch -c feat/chesscom-guest-report`.
2. Docs line first: add to the F11 row in `docs/product/phase-f-decisions.md`: "Manual login test before go-live: Lichess, Google, Chess.com link, export, delete, sign-out (build tools/dev-up.ps1 and a run-locally how-to first)." The row is a table cell, so the sentence goes in the "Waits for" cell after "Waits for CC1 to CC3." Separate commit.
3. API tests first in `api/tests/test_guest_upload.py`:
   - Chess.com report, linked same name (any case): 201, stored.
   - Chess.com report, no Chess.com link (Google user): 409, no rows.
   - Chess.com report, linked another name: 422 "The report is for another player".
   - Lichess report, Google user with only a Chess.com link: 409.
   - Old body without `provider`: treated as Lichess (existing tests stay green).
   - A Lichess id under a Chess.com report, and a uuid under a Lichess report: 422 validation.
4. `api/tests/test_guest_convert.py`: a Chess.com upload converts once its games are stored. `test_chesscom_import.py`: a Chess.com import converts a waiting guest upload.
5. Change `api/src/premove/profile/router.py`, `api/src/premove/sessions/guest.py` (and its module docstring), `api/src/premove/games/imports.py`. Run the API checks.
6. Regenerate the client: `npm run generate --workspace packages/api-client` (the command in `docs/how-to/regenerate-the-api-client.md`, checked at build time).
7. Web tests first, then code:
   - `web/lib/chesscom/games.test.ts`: `fetchChesscomGames` returns parsed games, counts skips, passes errors through.
   - `web/lib/report/run-report.test.ts`: a Chess.com run on `packages/chess-core/fixtures/chesscom/games.json` matches colours and builds a report. `site-error` mapping.
   - `web/lib/report/store.test.ts`: `reportKey` per provider. An old record reads as Lichess.
   - `web/lib/session/guest-store.test.ts`: `shouldRebuild` across providers. A version 1 record without provider reads as Lichess.
   - `web/lib/session/guest-upload.test.ts`: sends provider, maps 409 to `waiting`, new 422 detail to `refused`.
   - `web/app/guest-upload.test.tsx`: `waiting` keeps the record pending and shows the link message.
   - Report page component test (new `web/app/report/report-client.test.tsx` if none exists): the site choice changes the label and shows `NOT_AFFILIATED`.
8. Change `web/lib/chesscom/games.ts`, `web/lib/report/run-report.ts`, `web/lib/report/report.ts` (doc only), `web/lib/report/store.ts`, `web/lib/session/guest-store.ts`, `web/lib/session/guest-plan.ts` (doc only), `web/lib/session/guest-upload.ts`, `web/app/guest-upload.tsx`, `web/app/report/report-client.tsx`, `web/app/report/page.tsx`, `web/app/page.tsx`, `web/app/session/session-run.tsx`.
9. E2E: new `web/e2e/chesscom-guest.spec.ts`. Move `mockChesscom` and `archiveGame` from `chesscom-import.spec.ts` into `web/e2e/chesscom-api.ts` (same pattern as `lichess-export.ts`), so both specs share them. The spec:
   - Mocks the PubAPI with 3 archive games for `ccguest`.
   - Landing page, signed out: clicks the Chess.com report link. Sees `NOT_AFFILIATED`.
   - Types `ccguest`, Analyze, waits for the report, opens the guest session and plays it to the end (same helpers as `guest-session.spec.ts`).
   - Signs in with Google (fake). Home shows the link message. Upload is not refused.
   - Links `ccguest` on `/account`. Returns home. Guest upload answers 201. The Chess.com import upload answers 201.
   - Checks the completed guest session shows as done, the way `guest-upload.spec.ts` checks it.
10. Update docs (list below). Run `format:check` in web.
11. Push `feat/chesscom-guest-report`, open the PR, confirm CI is green, run /handoff.

## Files to create or change
- API: `api/src/premove/profile/router.py`, `api/src/premove/sessions/guest.py`, `api/src/premove/games/imports.py`.
- API tests: `api/tests/test_guest_upload.py`, `api/tests/test_guest_convert.py`, `api/tests/test_chesscom_import.py`.
- Client: `packages/api-client/openapi.json`, `packages/api-client/src/schema.d.ts` (generated).
- Web lib: `web/lib/chesscom/games.ts`, `web/lib/report/run-report.ts`, `web/lib/report/store.ts`, `web/lib/report/report.ts` (doc), `web/lib/session/guest-store.ts`, `web/lib/session/guest-plan.ts` (doc), `web/lib/session/guest-upload.ts`, with their tests.
- Web app: `web/app/page.tsx`, `web/app/report/page.tsx`, `web/app/report/report-client.tsx`, `web/app/guest-upload.tsx`, `web/app/session/session-run.tsx`, with their tests.
- E2E: new `web/e2e/chesscom-guest.spec.ts`, new `web/e2e/chesscom-api.ts`, `web/e2e/chesscom-import.spec.ts` (imports the helper). Existing guest specs that seed IndexedDB keep working because a missing provider means Lichess.
- Docs: see below.

## Tests (written first for chess logic)
- Chess logic here is only the colour match and the parse feed. Steps 7 (`run-report.test.ts`, `games.test.ts`) come before the code.
- API: `uv run pytest -q --tb=short -p no:cacheprovider --basetemp <job tmp> api/tests/test_guest_upload.py api/tests/test_guest_convert.py api/tests/test_chesscom_import.py` from the repo root (DB tests need Docker. If Docker stays off, CI runs them).
- Web: `npm run test --workspace web -- lib/chesscom lib/report lib/session app/guest-upload app/report`.
- E2E runs in CI. Locally only if RAM allows: `npx playwright test e2e/chesscom-guest.spec.ts`.

## Done means (each check has a command and its expected result)
- `uv run ruff check api && uv run mypy api/src api/tests`: no errors.
- The API pytest command above: all pass.
- `npm run lint --workspace web && npm run typecheck --workspace web`: clean.
- `npm run test --workspace web`: all pass, including `copy.test.ts`.
- `npm run format:check --workspace web`: clean.
- `git diff --stat main...`: source lines near 320.
- CI on the PR: python, web, e2e, docker, lint, secrets all green. E2E count rises by 1.

## Docs (what this change updates)
- `docs/product/phase-f-decisions.md`: the F11 line from the request.
- `docs/product/chesscom-design.md`: section 8 item 3 marked built, with the PR number from gh output.
- `docs/reference/glossary.md`: "guest record" now names its provider, if the entry describes the key.
- `web/app/privacy/page.tsx`: the guest paragraph (line 53) says a guest report can read Lichess or Chess.com public games from the browser. Already imports `NOT_AFFILIATED`.
- `ARCHITECTURE.md`: one line for `web/e2e/chesscom-api.ts` if it lists e2e helpers.
- Docstrings: `runReport`, `ReportInput.username`, `reportKey`, `GuestRecord`, `guest_upload`, `_stored_games`, the `guest.py` module docstring.
- `docs/process/issues-log.md` and `session-log.md` via /handoff.

## Decisions for Shrish (plain language: options, recommendation, why)
1. **Where the site choice lives.** (a) A radio choice on `/report`, plus two report links on the signed-out landing page. (b) A full username form on the landing page. Recommend (a). The landing page today has no report entry at all. Two links add it with little code, and the form logic stays in one place.
2. **Guest signs in before linking.** (a) The API answers 409 and the record waits until the user links the same site. (b) Keep today's "refused" at once. Recommend (a). With (b) the Chess.com guest always loses the report, since a Google account starts with no link. This also fixes the Lichess-guest-signs-in-with-Google case noted in the part 1 plan: that record now waits for part 4.
3. **One PR or two.** (a) One PR, about 320 source lines. (b) Split API and web. Recommend (a). It is under 400, and the e2e spec needs both halves.

## Risks and things out of scope
- Out of scope: linking both sites on one account and Google on a Lichess account (part 4). Email magic links. A server-side Chess.com fetch.
- A Lichess guest who signs in with Google now waits instead of being refused. The message says to sign in with Lichess. Part 4 lets them link Lichess.
- Chess.com archives refresh every 12 to 24 hours. A new player's latest games may be missing from the guest report. Same as the import.
- The guest report reads up to 24 monthly archives one at a time. A player with few games per month waits longer for 50 games. The progress text says "Fetching games from Chess.com". No new limit in this PR.
- Renaming `lichess-error` and the 422 detail touches strings that tests match. Both change together in this PR.
- Chess.com game ids in `guest_uploads.attempts` are uuids. Item rows store `origin_game_id` as text already, so no schema change. Checked at build time against `models.py`.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- None.

## Review (Cowork, 2026-12-05)

Verdict: approved. No required changes. Build it as one PR.

### Decisions
- 1: (a) radio on `/report` plus two landing links. Agreed.
- 2: (a) 409 waits instead of refusing. Agreed. It also fixes the Lichess-guest-signs-in-with-Google loss from part 1.
- 3: (a) one PR. Agreed. Keep the 150-line API split trigger.

### Notes, not blocking
- The guest report calls Chess.com straight from the browser, with no server plan or cooldown in front. Reopening `/report` must show the saved report, not fetch again. Fetch only on an explicit Analyze for a new site and name pair. Add one test that a saved report makes no Chess.com request.
- Keep the old Lichess key and the version 1 record readable, as planned. The existing guest specs prove it, so do not edit their seeds.
- The waiting message for a Lichess guest who signed in with Google should say "Sign in with Lichess to keep your report." exactly as planned. Part 4 can then change one string.
