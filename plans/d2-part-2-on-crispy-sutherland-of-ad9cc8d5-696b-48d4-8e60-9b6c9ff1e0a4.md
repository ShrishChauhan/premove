# D2 part 2: setup page, timezone from the browser, home link, Playwright reload test

- Status: done (Nov 23). PR #68, CI green.
- Session: D2 part 2 (Phase D row D2, `docs/product/phase-d-decisions.md`)
- Task: `/setup` page that reads and saves training settings through the part 1 API
- Branch: feat/setup-flow-web (new, from main at `9ff8e9d`)
- Date: 2026-11-23

## Context
- Part 1 (PR #67, merged as `9ff8e9d`) added `GET` and `PUT /training-settings`. GET gives 404 "Setup not done" before the first save.
- The D2 row's exit check: "API and Playwright tests pass. Values survive a reload". Part 2 delivers the Playwright half.
- No API change. The OAuth callback keeps redirecting to `/` (decision 1).
- Patterns to reuse:
  - `web/lib/auth/me.ts` `getMe`: server-side call with the cookie, never throws, string results. The new reader copies this shape.
  - `web/app/page.tsx`: reads cookies inside Suspense (Cache Components lesson).
  - `createApiClient` from `@premove/api-client`, type `components["schemas"]["TrainingSettingsBody"]`.
  - The `/api/*` rewrite in `web/next.config.ts`: the browser PUTs to `/api/training-settings` on the web origin, so the session cookie goes along.
  - `web/e2e/sign-in.spec.ts` and `e2e/fake-lichess.mjs`: sign-in as FakeUser.

## Goal
- A signed-in user opens `/setup` from the home page, picks cue time, length, weekly target and timezone, and saves. A reload shows the saved values.

## Docker
- No step needs Docker by default. Vitest, typecheck, lint and format checks run without it.
- Playwright needs the API, so Postgres and Valkey. CI runs it (job `e2e` has service containers). See decision 3.

## Steps (in order, with file paths)
1. `git checkout main; git pull; git checkout -b feat/setup-flow-web`.
2. Read the Next 16 guides the code touches, per `web/AGENTS.md`: forms and client components in `web/node_modules/next/dist/docs/` (or the repo root `node_modules`). Note any API that differs from the plan.
3. Tests first (Vitest), `web/lib/setup/training-settings.test.ts`, run red:
   - `getTrainingSettings`: 200 gives the values. 404 gives `"not-set"`. 401 gives `"signed-out"`. No cookie gives `"signed-out"` with no call. 500 and a network error give `"unreachable"`. The call sends the cookie to `/training-settings`.
   - `saveTrainingSettings`: 200 gives `"saved"`. 422 gives `"invalid"`. 401 gives `"signed-out"`. 500 and a network error give `"error"`. The request is a PUT with the JSON body.
   - `initialValues(saved, browserTimezone)`: saved values win. With no saved row: browser timezone, 10 minutes, 4 days, empty cue time (decision 2). An empty or unknown browser timezone falls back to "UTC". A legacy name such as "Asia/Calcutta" is kept as it is (review 1).
   - `timezoneOptions(supported, current)`: adds `current` when the browser list lacks it (for example an old name saved earlier), sorted.
4. Code, `web/lib/setup/training-settings.ts` (about 90 lines): the four functions above plus type `TrainingSettings`. `getTrainingSettings(baseUrl, cookie, fetch?)` mirrors `getMe`, with a 3 s timeout. `saveTrainingSettings(values, fetch?)` uses `createApiClient("/api", fetch)`.
5. Page, `web/app/setup/page.tsx` (server, about 45 lines): reads the cookie inside Suspense, calls `getTrainingSettings`.
   - `"signed-out"`: "Sign in to set up training" and the sign-in link (same full-page link as home).
   - `"unreachable"`: "Setup is not available right now."
   - Values or `"not-set"`: renders `SetupForm` with `saved` (or null).
6. Form, `web/app/setup/setup-form.tsx` (client, about 110 lines). Unstyled, like the report page.
   - Fields: `<input type="time">` "Reminder time" (required), radio "Session length" 5 or 10 minutes, radio "Days per week" 3, 4, 5 (plus the saved value when it is outside 3 to 5), `<select>` "Timezone" from `Intl.supportedValuesOf("timeZone")`.
   - The browser timezone is read in `useEffect`, not during render, so server and client HTML match.
   - Submit calls `saveTrainingSettings`. Status line with a test id: "Saved", "Check the values and try again" (422), "Sign in again" (401), "Saving failed. Try again" (other). The button is disabled while saving.
7. Home link, `web/app/page.tsx`: when signed in, add `<a href="/setup">Training settings</a>` above "Sign out". Update `web/app/page.test.tsx` only if needed (it renders the loading fallback, so likely no change).
8. Playwright, `web/e2e/setup.spec.ts` (about 50 lines):
   - Test 1, "values survive a reload": sign in through the fake Lichess, click "Training settings", fill 07:30, 5 minutes, 3 days, "America/New_York", save, see "Saved", reload, check all four. Then save 21:15, 10 minutes, 5 days, "Europe/Berlin", reload, check again. Two saves make the test pass on a reused local database where FakeUser already has a row.
   - Test 2: a signed-out visit to `/setup` shows the sign-in link.
   - The browser-timezone prefill is a Vitest check (`initialValues`), not Playwright. FakeUser's row persists between runs, so a "first visit" Playwright check would break on rerun.
9. Local checks (no Docker): `npm run test -w @premove/web`, `npm run typecheck -w @premove/web`, `npm run lint -w @premove/web`, `npm run format:check -w @premove/web`.
10. Docs: `ARCHITECTURE.md` web row for `app/setup` and `lib/setup`. `docs/product/phase-d-decisions.md`: "D2 part 2 done" line that records decision 1. No design-notes line (review 2). Check the API accepts "Asia/Calcutta" with `known_timezones()`. If not, add an issues log line. Run `format:check` again if a web doc changed (lesson).
11. Push `feat/setup-flow-web`, open the PR "Session D2 part 2: setup page and reload test", confirm CI is green (the `e2e` job runs the new spec), run /handoff.

## Files to create or change
- `web/lib/setup/training-settings.ts` (new), `web/lib/setup/training-settings.test.ts` (new)
- `web/app/setup/page.tsx` (new), `web/app/setup/setup-form.tsx` (new)
- `web/app/page.tsx` (one link)
- `web/e2e/setup.spec.ts` (new)
- `ARCHITECTURE.md`, `docs/product/phase-d-decisions.md`
- `docs/process/issues-log.md` (only if issues come up)
- Estimate: about 380 changed lines, tests included. Under the 400 rule.

## Tests
- Vitest: `web/lib/setup/training-settings.test.ts`, cases in step 3.
- Playwright: `web/e2e/setup.spec.ts`, two tests in step 8. CI runs it.
- No chess logic in this task.

## Done means (each check has a command and its expected result)
- `npm run test -w @premove/web`: all pass, new file included.
- `npm run typecheck -w @premove/web` and `npm run lint -w @premove/web`: clean.
- `npm run format:check -w @premove/web`: clean.
- CI on the PR: all jobs green, `e2e` lists `setup.spec.ts` with 2 passed.

## Docs
- JSDoc on every exported function and component (eslint-plugin-jsdoc).
- `ARCHITECTURE.md`, phase-d-decisions D2 line.
- No ADR and no glossary change. "Training settings" is already in the glossary.

## Decisions for Shrish (plain language: options, recommendation, why)
1. Where a new user lands after sign-in.
   - A: home keeps landing, with a "Training settings" link (recommended). No API change, and part 1 stays as merged. D4 builds the real home and can send new users to setup then.
   - B: the OAuth callback redirects to `/setup` when no row exists. Needs an API change and new API tests, which pushes this session over 400 lines.
2. Form defaults for a new user.
   - Recommended: browser timezone, 10 minutes, 4 days, cue time empty and required. The cue is the user's own plan, so the app should not pick it. 4 is the middle of the 3 to 5 offer.
   - Other: prefill a cue time such as 19:00. Faster, but a guess the user may never change.
3. Local Playwright run.
   - A: CI only (recommended). A local run needs Docker, the API, `next build` and Chromium on an 8 GB laptop. CI already has Postgres and Valkey.
   - B: run `npx playwright test e2e/setup.spec.ts` once locally. Needs Docker (`docker compose up -d`, then `docker compose stop`) and Shrish to quit the Claude desktop app. Use B only if CI fails and the log does not explain why.

## Risks and things out of scope
- Out of scope: visual design (C7 and C8), push reminders (D6), weekly plans (D4), a text cue, an OAuth redirect change.
- The rewrite must pass Content-Length on the PUT, or `LimitedBodyRoute` answers 411. A browser fetch with a JSON string sets it. Playwright test 1 proves it end to end.
- `Intl.supportedValuesOf` may list names that `tzdata` lacks. The API answers 422 and the form shows "Check the values and try again". Low risk, since tzdata keeps backward links.
- `<input type="time">` gives "HH:MM" with the default step. The API refuses seconds, so the form never sets `step`.
- The fake Lichess always signs in FakeUser, so tests share one row. The two-save test handles that.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- None

## Review (Cowork, 2026-11-23)

Verdict: approved with changes. Checklist items 1 to 11 pass. No API change, no dependency, no Docker. The Vitest cases cover every status of both calls. The two-save Playwright test handles the shared FakeUser row.

### Required changes
1. Timezone names. Chromium's ICU can report legacy names. For India it may report "Asia/Calcutta", not "Asia/Kolkata", in both `resolvedOptions().timeZone` and `Intl.supportedValuesOf("timeZone")`. Our first users are in India.
   - Playwright: do not hard-code "Asia/Kolkata". Use "Europe/Berlin" and "America/New_York", or pick an option that the select actually lists.
   - Vitest: add an `initialValues` case where the browser reports "Asia/Calcutta". The value is kept as it is.
   - Check once that the API accepts the legacy name: `uv run --package premove-api python -c "from premove.profile.training_settings import known_timezones as k; print('Asia/Calcutta' in k())"`. If it prints False, add an issues log line for a later session. Do not change the API here.
2. Design notes: skip the step 10 line. Decision 1 keeps the current landing, so no decision changes, and part 1 already added the Nov 23 line. Record decision 1 in the phase-d-decisions "D2 part 2 done" line instead.

### Decisions
1. Accepted A: home stays the landing page, with a "Training settings" link. D4 can route new users to setup.
2. Accepted as recommended: browser timezone, 10 minutes, 4 days, and an empty, required cue time.
3. Accepted A: Playwright runs in CI only. Use B only if CI fails and its log does not explain why.
