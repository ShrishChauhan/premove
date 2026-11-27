# D5 part 4: session page, progress sync, end screen

- Status: done. PR 4a merged (#91). PR 4b at step 12 (PR #92, CI green, e2e passed 3 times)
- Session: D5 part 4, split into 4a and 4b (sequential PRs, never stacked)
- Task: `/session` page per plans/refactored-frolicking-alpaca-of-1cc26f8c-2e47-4ca3-8ded-989dc46a263a.md (part 4 row) and phase-d-decisions.md "Session player (D5)"
- Branch: 4a `feat/session-player-sync`, then 4b `feat/session-player-screen` (from main after 4a merges)
- Date: 2026-11-26

## Context
- Parts 1 to 3c are merged (#84 to #90). The API has start, attempts and complete. `ItemPlayer` plays one item and calls `onDone(body)` once.
- No page plays a real session yet. Only `/lab/session` plays fixtures.
- HANDOFF next step 3: the `/session` page, API calls and the end screen. The page owns `startEngine` and calls `quit()` on unmount.
- The part 4 row also names which-blunder and why-check screens. `ItemPlayer` (3c) already shows both. Part 4 adds no new screen for them.
- Estimate: about 1,050 changed lines. Over 600, so two PRs. 4a ships code no page calls yet, as part 1 did.

## Goal
- A signed-in user opens `/session`, plays today's items one by one and sees an end screen with the next-game focus.
- Start, every attempt and complete reach the API in order. A failed save retries and never blocks play.
- Complete runs only after every attempt is saved.

## Steps (in order, with file paths)

### PR 4a: `feat/session-player-sync` (about 520 lines)
1. `git switch main && git pull --ff-only`, then `git switch -c feat/session-player-sync`.
2. First commit, lesson fix only:
   - `CLAUDE.md` line 140: replace "Laptop Chrome blocks chrome://inspect. Phone checks use Wi-Fi and allowedDevOrigins." with "Samsung USB debugging would not authorise. Phone checks use Wi-Fi and allowedDevOrigins."
   - `HANDOFF.md` line 22: replace with "Plan decision 5 changed: phone check over home Wi-Fi, not USB. Samsung USB debugging would not authorise."
   - Commit: "Fix the phone check lesson: USB debugging, not chrome://inspect".
3. Tests first: `web/lib/session/api.test.ts` and `web/lib/session/sync.test.ts` (failing). Cases under Tests.
4. `web/lib/session/api.ts` (new). Same shape as `web/lib/analysis/api.ts`: `createApiClient`, optional `fetch` and `baseUrl = "/api"`.
   - `fetchToday()` returns `{ ok: true, session: TodaySession }`, `"signed-out"` (401), `"setup"` (409, setup not done) or `"error"`.
   - `startSession(id)`, `saveAttempt(id, body)`, `completeSession(id)` return a `CallOutcome`: `"ok"` (200 or 201), `"signed-out"` (401), `"refused"` (404, 409, 422) or `"error"` (5xx, network).
5. `web/lib/session/sync.ts` (new). `createSync(calls, options)`: one serial queue for the session's API calls.
   - `start()`, `attempt(body)` and `complete()` add a task. Tasks run one at a time, in order. So attempts always follow start, and complete follows every attempt.
   - An `"error"` outcome retries after `RETRY_DELAYS_MS = [1000, 2000, 4000]`. After the last delay the queue pauses with state `"failed"`. `retry()` runs the failed task again.
   - Attempt saves are idempotent (a repeat gives 200), so a retry is always safe.
   - `"signed-out"` or `"refused"` stops the queue with that state. Nothing after it runs.
   - `onChange(state)` reports `"saving" | "saved" | "failed" | "signed-out" | "refused"`. `"saved"` means the queue is empty.
   - `options.sleep` replaces `setTimeout` in tests.
   - Adding a task never waits. The page calls `attempt` and shows the next item at once.
6. Run the 4a checks under "Done means".
7. Docs: phase-d-decisions "Session player" block, a "Progress sync (part 4a)" rule list. ARCHITECTURE `web/lib/session/` row: `api`, `sync`.
8. Commit. Push `feat/session-player-sync`, open the PR, confirm CI is green, run /handoff. /handoff comes before merge review.

### PR 4b: `feat/session-player-screen` (about 530 lines, after 4a merges)
1. `git switch main && git pull --ff-only`, then `git switch -c feat/session-player-screen`.
2. Tests first: `web/app/session/session-client.test.tsx` (failing).
3. `web/app/session/item-player.tsx`: `onDone(body, { dropped })`. The end screen needs `dropped` for `nextGameFocus`, and `attemptResult` already returns it. Update `item-player.test.tsx` (one assertion) and `lab-session-client.tsx` (ignores the second argument, no change needed).
4. `web/app/session/page.tsx` (new): a server page with a `Suspense` fallback "Loading…" around `SessionClient`. No cookie read: the browser calls the API, which checks auth.
5. `web/app/session/session-client.tsx` (new), `"use client"`. Screens by state:
   - Loading: "Loading today's session".
   - `"signed-out"`: "Sign in to train." and a link to `/api/auth/lichess/start`.
   - `"setup"`: "Finish setup first." and a link to `/setup`.
   - `"error"`: "Could not load today's session." and a "Try again" button.
   - `empty`: "No session today yet. Play a few rated games on Lichess, then come back." and a home link.
   - `completed`: "Today's session is done." and a home link. `missed`: "This session was missed." and a home link.
   - `scheduled` or `started`: item count and a "Start" button ("Continue" for `started`).
   - Playing: "Item n of m", one `ItemPlayer` with `key={item.item_id}`.
   - End: "Session done", the `nextGameFocus` sentence (`data-testid="next-game-focus"`), the save state, and a home link. `"failed"` shows "Could not save your results." and a "Retry" button that calls `sync.retry()`. `"signed-out"` shows the sign-in link.
6. Engine owner, in `session-client.tsx`:
   - When today's answer has items (`scheduled` or `started`), one effect calls `startEngine(ENGINE_URL)` and wraps it once in `itemEngine`.
   - Its cleanup calls `quit()`. A start that settles after unmount quits at once (live flag). This also covers the React dev double effect.
   - "Start" waits for the engine: "Loading the engine" shows until it is ready. A failed load shows "The engine did not load." and "Try again".
7. Flow, in `session-client.tsx`:
   - "Start" creates the sync, calls `sync.start()` and shows item 1. So POST start fires on the first item.
   - Each `onDone(body, { dropped })`: `sync.attempt(body)`, keep an `ItemResult` (kind, role, correct, skipped, dropped), show the next item. No wait on the save.
   - After the last item: `sync.complete()` and the end screen. The queue runs complete only after every attempt saved.
8. `web/app/page.tsx`: a "Today's session" link to `/session` for a signed-in user, above "Training settings". `web/e2e/sign-in.spec.ts`: one line that checks the link shows.
9. `web/e2e/session.spec.ts` (new). Cases under Tests.
10. Run the 4b checks under "Done means".
11. Docs (see Docs).
12. Commit. Push `feat/session-player-screen`, open the PR, confirm CI is green, run /handoff. /handoff comes before merge review.

## Files to create or change
- 4a new: `web/lib/session/api.ts`, `web/lib/session/api.test.ts`, `web/lib/session/sync.ts`, `web/lib/session/sync.test.ts`
- 4a change: `CLAUDE.md` (one lesson line), `HANDOFF.md` (one line), `docs/product/phase-d-decisions.md`, `ARCHITECTURE.md`
- 4b new: `web/app/session/page.tsx`, `web/app/session/session-client.tsx`, `web/app/session/session-client.test.tsx`, `web/e2e/session.spec.ts`
- 4b change: `web/app/session/item-player.tsx`, `web/app/session/item-player.test.tsx`, `web/app/page.tsx`, `web/e2e/sign-in.spec.ts`, `docs/product/phase-d-decisions.md`, `ARCHITECTURE.md`, `docs/product/roadmap.md` (D5 status, if it has a D5 row)

## Tests (written first for chess logic)
4a, vitest, fake `fetch` as in `web/lib/analysis/api.test.ts`:
- `api.test.ts`: `fetchToday` maps 200, 401, 409, 500 and a thrown fetch. Each POST sends the right path and body. 200 and 201 give `"ok"`. 401, 404, 409, 422, 500 and a network error map as in step 4.
- `sync.test.ts`, fake calls and an instant `sleep`:
  - Start, three attempts, complete run in that order, one at a time.
  - `attempt` returns before its save ends.
  - An `"error"` attempt retries with delays 1000, 2000, 4000 and then succeeds. The next attempts wait behind it.
  - Four errors in a row pause the queue as `"failed"`. Complete does not run. `retry()` resumes, and complete runs after.
  - `"refused"` and `"signed-out"` stop the queue. Later tasks never run.
  - State goes `"saving"` then `"saved"` when the queue empties.

4b, vitest with Testing Library. `ItemPlayer`, `startEngine` and `fetch` are mocked (`vi.mock`):
- `session-client.test.tsx`: each load state shows its text (signed-out, setup, error, empty, completed, missed). Start calls start once and shows item 1. Two `onDone` calls show item 2, then the end screen with the focus sentence. A failed save shows the next item at once. Unmount calls `quit()`. An engine start that settles after unmount also quits.

4b, Playwright `web/e2e/session.spec.ts`, real Stockfish WASM, API mocked with `page.route("**/api/sessions/**")`. No sign-in needed: the page only calls the mocked routes.
- Full session, five items built from the `/lab/session` fixtures (FENs with both kings):
  1. warm-up puzzle "Re8+ Rxe8 Rxe8#": play e2e8, then e1e8. Expect `correct: true, hints_used: 0`.
  2. core better_move from the start position: tap Hint once, then play e2e4. Expect `correct: false, hints_used: 1`.
  3. core which_blunder (f2f3): pick "f3". Expect `correct: true, hints_used: 0`.
  4. stretch anything_here (Rxd8+): tap Skip. Expect `skipped: true, correct: false`.
  5. close better_move (Qc8#): play c5c8. Expect `correct: true`.
  - Moves tap square buttons by their labels (`e2 white pawn`, then `e4`).
  - A why check may follow a correct critical item. Engine runs differ, so a helper answers it when shown. It waits for the "Why" group or the next "Item n of 5".
  - The mock fails the first attempt POST for item 2 with 500. The retry succeeds.
- Assertions:
  - Start is called once, before any attempt.
  - The attempt bodies, without `time_ms`, match the expected list above, one per item. Item 2 is sent twice with the same body.
  - Each `time_ms` is an integer from 0 to 3,600,000.
  - Item 3 shows before the item 2 retry ends. So the failed save did not block play.
  - Complete is called once, after every attempt got 2xx.
  - The end screen shows the puzzle focus sentence. Misses are 1 better_move and 1 anything_here, a tie, so the warm-up kind wins.
- Empty state: `status: "empty"` shows the empty text and the home link. No engine starts.

## Done means (each check has a command and its expected result)
- 4a: `npm run test -w @premove/web`: all pass (231 plus the new ones), 0 failed.
- 4a and 4b: `npm run typecheck -w @premove/web`, `npm run lint -w @premove/web`, `npm run format:check -w @premove/web`: clean.
- 4a: `git diff --stat main`: about 600 lines or fewer.
- 4b: `npm run test -w @premove/web`: all pass. `git diff --stat main`: about 600 lines or fewer.
- 4b: `npx playwright test session` in `web/` after `npm run build`: passes. Locally this needs Docker (the config starts the real API). If memory is tight, CI runs it. CI green on the PR is the check.
- Each PR: CI green on all jobs.

## Docs (what this change updates: docstrings, reference, how-to, ADR, README, glossary)
- `phase-d-decisions.md` "Session player (D5)":
  - 4a: "Progress sync (part 4a)": one serial queue, retry delays, stop on 401 and refusals, complete only after every save.
  - 4b: "Session page (part 4b)": load states, the engine start and quit, start on the first item, replay from item 1 for a started session, end screen.
- `ARCHITECTURE.md`: `web/lib/session/` row adds `api` and `sync`. `web/app/session/` row adds the `/session` page and `SessionClient`.
- `roadmap.md`: D5 marked done in 4b, if the file tracks it.
- Docstrings on every new export. No ADR: no new technology.

## Decisions for Shrish (plain language: options, recommendation, why)
1. Reopening a started session. `GET /sessions/today` does not say which items have attempts.
   - Option A (recommended): replay from item 1. Saved items resend, and the API keeps the first row (200). No API change.
   - Option B: add the attempted item ids to the today answer and resume after them. That is an API change and a client regeneration, outside part 4.
   - Why A: a reopen mid-session is rare, and a replay costs at most a few minutes. The rating reads only first attempts.
2. Save failures after the retries. Recommended: pause the queue and show "Could not save your results" with a Retry button on the end screen. Option: retry forever in the background. That hides a dead network from the user.
3. The issues log line (docs/process/issues-log.md, 2026-11-26) also names chrome://inspect. Recommended: leave it. It records what was tried that day. Option: reword it to match the lesson.
4. Split: 4a sync and API calls, 4b page and e2e (recommended). One 1,050-line PR breaks the 600-line rule.

## Risks and things out of scope
- Out of scope: styling (C6b restyle), the guest session (D5 guest), push and reminders (D6), saving why answers, the D3 browser import, a leave-page warning while saves are pending.
- A tab closed before the queue empties loses unsaved attempts. Start and complete are idempotent, and the next open replays (decision 1).
- E2E engine paths: two equal engine runs can differ. The spec avoids wrong moves and answers the why check only when shown. The which-blunder item could drop if the engine puts f3 in its top 2. The lab fixture shows three choices at 100,000 nodes, so this is unlikely. A drop would show as a skipped body, and the spec would fail loudly.
- The Playwright config starts the real API, Postgres and Valkey even for a mocked spec. CI has them. Locally, run Docker within the 3 GB limit, or leave the run to CI.
- 4a alone ships code no page calls yet. 4b uses it.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- None. `@premove/api-client`, Testing Library, vitest and Playwright are already in place.

## Review (Cowork, 2026-11-26)

Verdict: approved with changes. The 4a and 4b split, the serial sync queue that never blocks play, complete only after every save, and the engine owner with a live flag are right.

### Required changes
1. E2E engine noise. The spec runs real Stockfish in CI, and two equal runs disagree on 1 label in 5. Make every engine-dependent outcome robust:
   - Which blunder: use a fixture where the played move loses 3 pawns or more, such as a move that hangs the queen, so the engine can never rank it in its top 2. Keep f2f3 out of the spec.
   - Own-game items: play only the stored target move, as planned, so the verdict never waits on an engine eval.
   - Run the spec 3 times locally or in CI before the PR is ready (`--repeat-each=3`). Record the result in the PR body.
2. Decision 1 follow-up. Add one line to docs/process/issues-log.md: a started session replays from item 1. The fix is the attempted item ids in the today answer. Revisit when reopen events show up.

### Decisions
1. Accepted: option A, replay from item 1.
2. Accepted: pause after the retries, with a Retry button on the end screen.
3. Accepted: leave the issues log line as it is.
4. Accepted: 4a then 4b, sequential.
