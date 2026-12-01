# Focus check-in PR 3: the /focus page and the home link

- Status: draft
- Session: Focus check-in PR 3 (parent plan `plans/the-focus-check-in-row-delegated-whistle-of-edfa812b-53cd-4978-8ba9-0628f5efec55.md`, PR 3 row. Its Cowork review applies.)
- Task: the `/focus` page (propose, ask, confirm turns) and one home link from `GET /focus`
- Branch: `feat/focus-check-in-web`, from main after #121 merges
- Date: 2026-12-01

## Context

PR 1 added the `user_focus` table and the turns. PR 2 (#121, open, CI green) added `GET /focus`, `GET /focus/check-in`, `PUT /focus` and the client types. No web page calls them yet. This PR lets a user agree to a focus in two taps and see it on the home page.

Handoff summary:
- Stopped after PR 2. #121 is open, CI green, waiting for Cowork diff review and merge.
- No failing tests. 726 API tests pass.
- Shrish approved 200 on a repeat save and the row lock.
- Next step: this PR, from main once #121 merges. The focus client types exist only on #121 until then.

Facts from PR 2 that shape this PR:
- `GET /focus` returns `FocusStatus {due, active}`. `active` is `{kind, label, ends_on}`. One query.
- `GET /focus/check-in` returns `CheckInAnswer`: `state` (`propose` or `ask`), `propose_text`, `ask_text`, `proposals` (kind, label, misses, evidence), `choices` (all four kinds, round order), `due`, `active`, `games`. 409 without setup.
- `PUT /focus {focus}` returns 201 with `FocusSaved` for a new row. A repeat of the active kind returns 200 with the same `FocusSaved` body. The OpenAPI file declares that 200 with no body (see Decision 1).
- `FocusSaved.confirm` holds the confirm line, for example "Focus set: Convert winning positions, until Tue Dec 8."

## Goal
- `/focus` shows the first turn from the server. "Yes" saves the top proposal. "Other options" shows the ask turn. Picking a kind saves it.
- A 201 and a 200 both show the server's confirm line, then links to today's session and home.
- The home page shows "Weekly check-in" when due, else "Focus: {label}, until {day}". Both link to `/focus`.
- Every sentence on the turns comes from the server. The web adds button labels and status lines only.
- Current web styles only: the classes the collection and home pages use. No new tokens, fonts or components.

## Design

### `web/lib/focus/api.ts`
Same shape as `web/lib/concepts/api.ts` and `web/lib/session/api.ts`. Never throws.
- Types from `@premove/api-client`: `CheckInAnswer`, `FocusStatus`, `FocusSaved`, `Focus`.
- `getFocus(fetch?, baseUrl = "/api")`: `{ok: true, status}` | `"signed-out"` (401) | `"setup"` (409) | `"error"`.
- `getCheckIn(fetch?, baseUrl)`: `{ok: true, answer}` | `"signed-out"` | `"setup"` | `"error"`.
- `saveFocus(focus, fetch?, baseUrl)`: `{ok: true, saved}` for 200 or 201 | `"signed-out"` | `"setup"` | `"error"`. A 422 is `"error"`.
- `formatDay(iso)`: `"2026-12-08"` to `"Tue Dec 8"`, the server's confirm format. Parses the date as UTC so the day never shifts.

### `web/lib/focus/check-in.ts`: pure reducer
Pattern of `web/lib/session/player.ts`: an action that does not fit the phase returns the same state.

| Phase | Holds | Actions accepted | Next |
|---|---|---|---|
| `loading` | | `loaded(result)` | `propose`, `ask`, `signed-out`, `setup`, `error` |
| `error` | | `retry` | `loading` |
| `propose` | answer, `failed` | `other`, `pick(kind)` | `ask`, `saving` |
| `ask` | answer, `failed` | `pick(kind)` | `saving` |
| `saving` | answer, from turn, kind | `saved(result)` | `confirmed`, back to the turn with `failed: true`, `signed-out`, `setup` |
| `confirmed` | `FocusSaved` | none | end |
| `signed-out`, `setup` | | none | end |

- `loaded` picks `propose` or `ask` from `answer.state`.
- "Yes" sends `pick(proposals[0].kind)`. In `propose`, `pick` accepts only that kind.
- `otherChoices(answer)`: the choices whose kind has no proposal. The ask turn lists proposals first (label and evidence), then these. No kind shows twice.
- `start(state)`: true when `pick` would be accepted. The click handler checks it before calling `saveFocus`, so a double tap sends one PUT. The server makes a second PUT harmless anyway (200).

### `web/app/focus/page.tsx` and `focus-client.tsx`
- `page.tsx`: same frame as `web/app/collection/page.tsx` (`main` with the same classes, `Suspense`).
- `FocusClient`: `useReducer(checkIn)`, loads once per mount and per Try again (the `live` flag pattern of `CollectionClient`).
- Screens, each with a test id:
  - `focus-loading`: "Loading your check-in".
  - `focus-signed-out`: "Sign in to set your focus." and the `SIGN_IN` link from `session-run.tsx`.
  - `focus-setup`: "Finish setup first." and a link to `/setup`.
  - `focus-error`: "Could not load your check-in." and Try again.
  - `focus-propose`: heading "Weekly check-in", each `propose_text` line, buttons "Yes" and "Other options".
  - `focus-ask`: heading "Weekly check-in", each `ask_text` line, one button per proposal with its evidence under it, then one button per `otherChoices` kind.
  - `focus-confirmed`: `saved.confirm`, a link "Today's session" to `/session`, and `Home`.
- When `answer.active` is set, `focus-active` shows "Current focus: {label}, until {formatDay(ends_on)}" above the turn. The user can still change it, which starts a new 7 days (parent plan).
- After a failed save the turn shows `focus-save-error`: "Could not save your focus. Try again." The buttons stay.
- Buttons are disabled while saving.

### Home link: `web/app/focus-link.tsx`
- A client component, like `AnalyzeOnOpen`. It calls `getFocus()` once per mount. The home page renders it in the signed-in branch, above "Today's session".
- `due`: link "Weekly check-in" to `/focus`. Active: link "Focus: {label}, until {formatDay(ends_on)}" to `/focus`.
- Loading, `error`, `signed-out` and `setup` render nothing. The home page keeps its other links. Setup users already see "Training settings".
- Why a client component: the home render does not wait on a second server call, and tests can mock it. See Decision 2.

## Steps (in order, with file paths)
1. After #121 merges: `git switch main`, `git pull`, `git switch -c feat/focus-check-in-web`.
2. Decision 1 (if approved): in `api/src/premove/focus/router.py`, declare the 200 of `PUT /focus` with `"model": FocusSaved`. Regenerate: `uv run python -m premove.openapi_export packages/api-client/openapi.json`, then `npm run generate -w @premove/api-client`. Run `uv run pytest -q --tb=short -p no:cacheprovider api/tests/test_focus_routes.py`.
3. Tests first: `web/lib/focus/api.test.ts` and `web/lib/focus/check-in.test.ts`.
4. `web/lib/focus/api.ts`, then `web/lib/focus/check-in.ts`. Run `npm run test -w @premove/web -- lib/focus`.
5. Tests first: `web/app/focus/focus-client.test.tsx` (mocks `@/lib/focus/api` as `collection-client.test.tsx` does).
6. `web/app/focus/page.tsx`, `web/app/focus/focus-client.tsx`.
7. Tests first: `web/app/focus-link.test.tsx`. Then `web/app/focus-link.tsx` and the one line in `web/app/page.tsx`.
8. `web/e2e/focus.spec.ts`: mocked `**/api/focus/check-in` and `**/api/focus`. Runs in CI.
9. Checks: `npm run test -w @premove/web`, `npm run lint -w @premove/web`, `npm run typecheck -w @premove/web`, `npm run format:check -w @premove/web`.
10. Docs step (see Docs).
11. Push `feat/focus-check-in-web`, open the PR, confirm CI is green, run /handoff. /handoff comes before merge review.

## Files to create or change
- Create: `web/lib/focus/api.ts`, `web/lib/focus/api.test.ts`, `web/lib/focus/check-in.ts`, `web/lib/focus/check-in.test.ts`, `web/app/focus/page.tsx`, `web/app/focus/focus-client.tsx`, `web/app/focus/focus-client.test.tsx`, `web/app/focus-link.tsx`, `web/app/focus-link.test.tsx`, `web/e2e/focus.spec.ts`.
- Change: `web/app/page.tsx` (one line).
- Decision 1 only: `api/src/premove/focus/router.py` (one line), `packages/api-client/openapi.json`, `packages/api-client/src/schema.d.ts`.
- Docs: `ARCHITECTURE.md`, `docs/product/phase-d-decisions.md`, `docs/product/design-notes.md` (only if the review changes something).
- Estimate: about 250 lines without tests, as the parent plan says.

## Tests (written first for the reducer and the API mapping)
- `api.test.ts` (fake fetch): each call maps 200, 401, 409, 500 and a thrown fetch. `saveFocus` maps 201 and 200 to the same `{ok, saved}`, and 422 to `"error"`. It sends `PUT /focus` with `{focus}`. `formatDay("2026-12-08")` gives `"Tue Dec 8"`. A single-digit and a two-digit day.
- `check-in.test.ts`: `loaded` reaches `propose` or `ask` from `state`, and `signed-out`, `setup`, `error` from the result. `other` moves `propose` to `ask`. `other` in `ask` changes nothing. `pick` of the top kind in `propose` reaches `saving`. `pick` of another kind in `propose` changes nothing. `pick` while `saving` changes nothing. `saved` ok reaches `confirmed`. `saved` error returns to the same turn with `failed`. `retry` works only from `error`. `otherChoices` drops proposed kinds and keeps round order. `start` matches the accepted cases.
- `focus-client.test.tsx`: loading, signed-out, setup, error with Try again reloading. Propose renders the server lines. "Yes" calls `saveFocus` with the top kind and shows the confirm line. A repeat answer (same `FocusSaved` from a 200) shows the confirm line too. "Other options" shows the ask turn with proposals, evidence and no duplicate kind. Picking a choice saves that kind. A failed save shows `focus-save-error` and keeps the buttons. The active line shows label and day.
- `focus-link.test.tsx`: due shows "Weekly check-in" with `href="/focus"`. Active shows "Focus: Convert winning positions, until Tue Dec 8". Error, signed-out and setup render no link.
- `page.test.tsx`: unchanged. It still passes.
- `web/e2e/focus.spec.ts`: open `/focus` with a mocked propose answer. Click "Yes". Assert the PUT body is `{"focus": "conversion"}` and the confirm line shows. Assert the "Today's session" link points to `/session`. A second case starts in `ask`, picks a choice, and gets a 200 repeat answer: the confirm line still shows.

## Done means (each check has a command and its expected result)
- `npm run test -w @premove/web`: all pass, including the 4 new files.
- `npm run lint -w @premove/web`, `npm run typecheck -w @premove/web`, `npm run format:check -w @premove/web`: clean.
- Decision 1: `uv run pytest -q --tb=short -p no:cacheprovider api/tests` passes. `git diff --exit-code -- packages/api-client` exits 0 after regeneration.
- CI green on the PR, including e2e. Full `next build` and Playwright run in CI only (dev machine limits).

## Docs (what this change updates)
- `ARCHITECTURE.md`: a `web/app/focus/` row and a `web/lib/focus/` row.
- `docs/product/phase-d-decisions.md`: the PR 3 done line. Mark the Focus check-in session row done.
- `docs/product/design-notes.md`: one dated line, only if Cowork changes the wording or flow.
- Docstrings on every exported function, as in `web/lib/concepts/api.ts`.

## Decisions for Shrish (plain language: options, recommendation, why)
1. The repeat save's body in the API contract. The server returns the saved focus on a 200 repeat, but the OpenAPI file says that 200 has no body. Options: (a) declare the body in `router.py`, one line, and regenerate the client, or (b) leave the API and read the body in the web without a type. Recommendation: (a). The client type then matches what the server sends, and the scope asks that 200 shows the confirm line. It is the only API change in this PR.
2. The home link. Options: (a) a small client component that calls `GET /focus` from the browser, or (b) a server call next to `getMe`. Recommendation: (a). The home page renders without waiting for it, and tests mock it like the collection page. The link appears a moment after the page.
3. `/focus` when a focus is already active. Options: (a) show "Current focus: X, until D" above the normal turns, or (b) show only the active focus with a "Change focus" button. Recommendation: (a). It reuses the turns with no new state, and a mid-week change is allowed by the parent plan.

## Risks and things out of scope
- Out of scope: styling or a reskin (Phase F: no new tokens, fonts or components), the Monday push and recap (D7), free-text goals, any LLM text, prefetching the session after confirm.
- The e2e cannot test the home link: the home page signs in on the server, which Playwright cannot mock. Unit tests cover it.
- `formatDay` must match the server's confirm format. The test pins `"Tue Dec 8"`.
- The branch cannot start until #121 merges. Its client types are not on main yet.
- If the diff passes 400 lines, the home link moves to its own PR from main after this one merges.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- None. New folders are `web/app/focus/` and `web/lib/focus/`, inside `web/`.

## Review (Cowork, 2026-12-01)

Verdict: approved. No required changes. Build after #121 merges.

### Decisions for Shrish
- Decision 1: (a), declare the 200 body. Agreed. The contract must match what the server sends. Keep it the only API change.
- Decision 2: (a), client component. Agreed. `GET /focus` is one query, so the extra browser call is cheap. Reserve the link's height while loading, so the home links do not jump.
- Decision 3: (a), active line above the turns. Agreed. When the top proposal equals the active kind, "Yes" gets a 200 and the confirm line. That reads correctly, so no special case is needed.

### Notes, not blocking
- Home order: the plan puts the link above "Today's session". Keep that only for the due state. A focus agreed after a session starts applies from tomorrow, so the check-in should come first when due. When a focus is active, show the line under "Today's session", so the main action stays first. One condition, no new state.
- After confirm, the "Today's session" link opens a session built with the new focus. The PR 2 cache drop and stale check already cover this. Add one line to the e2e that the link exists, as planned. Do not test the rebuild in e2e.
- The Claude Design project "home and focus check-in" is a later reskin input. Do not pull its styles into this PR.
- Keep the 400-line split fallback as written.

## Build notes (2026-12-01)
- Shrish approved Decisions 1, 2 and 3 as recommended.
- Home order from the review: `FocusLink` wraps the "Today's session" link as children. Due puts the check-in link above it. Active puts the focus line below it.
- While `GET /focus` loads, an empty line of the link's height sits below "Today's session". The links below it do not move.
