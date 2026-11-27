# D5 guest: first session in the browser

- Status: in progress, part 2 done (step 16). Approved with changes (Cowork, 2026-11-27)
- Session: D5 guest (phase-d-decisions.md session plan row "D5 guest")
- Task: a guest plays a first session built in the browser from the report's analyzed games. Sign-in uploads its attempts once.
- Branch: three sequential PRs, each from main after the previous one merges
  - Part 1 `feat/session-player-guest-plan`: guest move rows and the planner port, golden cases shared with Python
  - Part 2 `feat/session-player-guest-play`: IndexedDB guest record, report hook, guest play on `/session`
  - Part 3 `feat/session-player-guest-upload`: attempts fields on `POST /guest-upload`, upload on sign-in
- Date: 2026-11-27

## Context
- Main is at #92 (D5 part 4b merged). HANDOFF has no failing tests.
- Phase D promise: a visitor gets the report and plays the first session without sign-in. Sign-in saves both.
- What exists:
  - `POST /guest-upload` (`api/src/premove/profile/router.py`) stores `client_id`, report and attempts as JSONB. Idempotent on `(user_id, client_id)`. No web code calls it.
  - `GuestAttempt` has `epd, solution_uci, correct, hints_used, time_ms`. It lacks kind, role, skipped, origin, the 1-hour cap and the "correct means unaided" rule that `AttemptBody` has.
  - The report saves only the finished `Report` in IndexedDB (`web/lib/report/store.ts`, DB `premove` v1, store `reports`). Move facts and engine lines are dropped after `buildReport`.
  - `ItemPlayer` takes a `TodayItem` and runs its own searches. `createSync(calls)` takes injected calls, so an IndexedDB sink fits with no change to `sync.ts`.
  - The Python planner (`api/src/premove/sessions/compose.py`, `candidates.py`) has no TS port and no shared fixture.
- What a guest session is, given the Python rules with no puzzles, attempts or solved items:
  - Warm-up from `last_game_moment` on the newest game. Core: own-game items only, round-robin, up to 4 at 10 minutes. No stretch (puzzle only). No close (needs a solved item or a puzzle).
  - The RNG is never called, so the result is deterministic. That makes a shared golden file exact.

## Goal
- A guest finishes the report, taps "Play your first session", and plays it with the D5 player on `/session`.
- The session, its status and its attempts live in IndexedDB. Nothing leaves the browser before sign-in.
- After sign-in the home page uploads the report and the attempts once. The API stores them with kind, role and origin.

## Steps (in order, with file paths)

### Part 1: `feat/session-player-guest-plan` (about 520 lines, about 150 of them fixture JSON)
1. Branch from main.
2. Write the shared golden cases first: `api/tests/fixtures/sessions/guest_sessions.json`. Shape `{ "cases": [ { "name", "minutes", "moves": [...], "expected": [...] } ] }`. Move rows use the existing `load_move` format (`game_id` UUID, `minutes` offset for `played_at`, `ply`, `epd`, `move_uci`, `best_move_uci`, `eval_before`/`eval_after` as `{"cp"}` or `{"mate"}`, `error`, `tags`). Expected items hold `role, kind, epd, solution_uci, game_id, ply`. Cases:
   - `ten-minutes`: newest game has a forcing error (warm-up `better_move`). Older games give all four sources, one position reached by two sources, and more own-game items than the cap of 3, so the fourth core slot is filled by own games.
   - `five-minutes`: same moves at 5 minutes, 2 core items.
   - `quiet-newest-game`: newest game has no error, only a `criticality:critical` good move. Warm-up uses the played move.
   - `nothing-to-train`: good moves only, no critical tag. Expected `[]`.
3. Python test first: `test_guest_golden_sessions` in `api/tests/test_session_compose.py`, parametrized by case name. It builds `PlannerInput(moves=...)` with `load_move`, runs `compose(inputs, minutes, seed=0)`, and compares the subset fields. This proves the cases match the Python planner before any TS exists. Build the expected lists by running the Python planner, then check each by hand against the rules.
4. TS test: `web/lib/session/guest-plan.test.ts` reads the same file with `readFileSync(new URL("../../../api/tests/fixtures/sessions/guest_sessions.json", import.meta.url))`, as chess-core tests read their fixtures. Plus unit tests for each source rule and the arrange order.
5. Port: `web/lib/session/guest-plan.ts`. Exports `GuestMove` (TS mirror of `MoveRow`) and `planGuest(moves, minutes: 5 | 10): PlannedGuestItem[]`. Ports only:
   - `is_conversion_miss`, `conversion_misses`, `better_moves`, `anything_here`, `which_blunders`, `last_game_moment` from `candidates.py`, with the same thresholds (70, 65, 35, 25) and sort by `(game_id, ply)` in code-unit order.
   - From `compose.py`: `CORE_COUNT`, `OWN_GAME_MAX`, the round-robin `own_items`, the `claim` rule (one item per position), the own-game fill when puzzles run out, and `_arrange` (permutations in Python's index order, fewest same-kind neighbours, first wins).
   - Not ported: puzzles, rating estimate, targets, themes, focus, stretch, close, seed. A comment names the Python source of each function.
   - Reuse: the forcing check in `web/lib/session/hints.ts`, win chance and mover drop from `@premove/chess-core`.
6. Move rows from the report: `web/lib/session/guest-moves.ts`, `guestMoves(games, jobs, analyses, color)`. Same rule as `store.load_inputs`: user moves of the newest 20 analyzed games. `epd` is `fenBefore` without the move counters. `best_move_uci` is the first engine line's move. A move without an engine line stays out. `error` and the criticality tag come from chess-core `moveFacts`. Evals are converted to White's view if `AnalyzedMove` holds them in the mover's view (check at build, test both colors). Test file `web/lib/session/guest-moves.test.ts`.
7. CI: `.github/scripts/ci-changes.sh` runs the web job when `api/tests/fixtures/sessions/guest_sessions.json` changes, so a fixture edit runs both ports.
8. Docs step (see Docs). Push, open the PR, confirm CI green, /handoff.

### Part 2: `feat/session-player-guest-play` (about 600 lines)
9. Branch from main after part 1 merges.
10. Tests first for `web/lib/session/guest-store.ts` pure functions (`guest-store.test.ts`):
    - `newGuestRecord(username, items, clientId, now)`: status `scheduled`, upload `pending`. Item ids are `${gameId}:${ply}:${kind}`. Items are `TodayItem` with `source: "user_game"`, `themes: []`, `rating: null`.
    - `withAttempt(record, body, item)`: the first attempt per item wins, as the server keeps the first row.
    - `withStatus(record, status)`: scheduled to started to completed only.
    - `shouldRebuild(record, username)`: rebuild when no record, another username, or the record is still `scheduled` with no attempts. A started session never changes, as on the server.
11. IndexedDB I/O in the same file: `loadGuest()` and `saveGuest(record)`, one key `current` in a new object store `guest`. `web/lib/report/store.ts` exports its open function and moves to version 2. `onupgradeneeded` creates each missing store, so a v1 database keeps its reports. jsdom has no IndexedDB, so the I/O is covered by Playwright, as the report store is today.
12. Report hook: `web/lib/report/run-report.ts` returns `guestMoves` beside the report (games, jobs and analyses are in scope there). `run-report.test.ts` checks it. `web/app/report/report-client.tsx`, on the `"full"` save: `planGuest(moves, 10)`, then `saveGuest` when `shouldRebuild`. After the save it shows a "Play your first session" link to `/session` when the record has items.
13. Refactor first, no behavior change: move the play part of `web/app/session/session-client.tsx` (engine owner, Start/Continue, item flow, end screen) into `web/app/session/session-run.tsx`. Props: `items`, `started`, `calls: SyncCalls`, `signedIn`. Existing `session-client.test.tsx` cases pass unchanged.
14. Guest branch in `SessionClient`: when `fetchToday` gives `signed-out`, read `loadGuest()`.
    - Record with items, not completed: `SessionRun` with guest calls. `start` sets `started`, `attempt` runs `withAttempt`, `complete` sets `completed`. Each returns `"ok"`, or `"error"` when IndexedDB fails, so the existing Retry path works.
    - Completed record: "First session done" plus the sign-in link.
    - No record or no items: today's signed-out screen plus a link to `/report`.
    - The end screen shows "Sign in with Lichess to save this session" for a guest.
15. Tests: new cases in `web/app/session/session-client.test.tsx` with `@/lib/session/guest-store` mocked (guest plays, guest completed, no record). Playwright `web/e2e/guest-session.spec.ts`: seed IndexedDB with a fixed guest record (the which-blunder queen-hang fixture and stored-move items from `session.spec.ts`), play every item with stored moves and real Stockfish WASM, check the end screen and that the record reads `completed` with one attempt per item. `web/e2e/report-flow.spec.ts` checks the "Play your first session" link after the report.
16. Docs step. Push, PR, CI green, /handoff.

### Part 3: `feat/session-player-guest-upload` (about 420 lines without the generated client)
17. Branch from main after part 2 merges.
18. API tests first in `api/tests/test_guest_upload.py`: update the valid body. New tests `test_stored_attempts_keep_kind_role_and_origin`, `test_skipped_attempt_cannot_be_correct`, `test_hinted_attempt_cannot_be_correct`, `test_attempt_over_one_hour_is_rejected`, `test_attempt_without_origin_is_rejected`, `test_puzzle_kind_is_rejected`.
19. `api/src/premove/profile/router.py` `GuestAttempt` adds `kind` (the four own-game kinds), `role` (`warm_up` or `core`), `skipped: bool = False`, `game_id` (Lichess id, 8 letters and digits), `ply` (1 or more), and caps `time_ms` at `MAX_ITEM_MS` from `premove.sessions.schemas`. A model validator applies the `AttemptBody` rules: skipped is not correct, a hint is not correct. Move both rules into one shared function in `sessions/schemas.py` used by both models. Storage stays JSONB in `guest_uploads`. No migration.
20. Regenerate `openapi.json` and `packages/api-client` as `docs/how-to/` (API client guide) says.
21. Web tests first: `web/lib/session/guest-upload.test.ts` with `fetch` mocked. `uploadGuest(record, report)` posts `{ client_id, report, attempts }` to `/api/guest-upload`. 201 and 200 give `done`, 422 gives `refused` (a report of another player), 401 gives `signed-out`, others give `error`.
22. `web/app/guest-upload.tsx`, a client component in the signed-in branch of `web/app/page.tsx`. On mount: `loadGuest()`. When upload is `pending`, read the saved report for `record.username`, upload, then save the upload state. `done` shows "Your first session is saved." `refused` shows "This report is for another Lichess player, so it stays on this device." `error` retries on the next open. Test `web/app/guest-upload.test.tsx`.
23. Playwright `web/e2e/guest-upload.spec.ts`: seed IndexedDB with a FakeUser report and a guest record with 2 attempts, sign in through fake Lichess, wait for the 201 on `/api/guest-upload` and the saved line. Reload: no second request is sent.
24. Docs step. Push, PR, CI green, /handoff.

## Files to create or change
- Part 1: create `api/tests/fixtures/sessions/guest_sessions.json`, `web/lib/session/guest-plan.ts`, `guest-plan.test.ts`, `guest-moves.ts`, `guest-moves.test.ts`. Change `api/tests/test_session_compose.py`, `.github/scripts/ci-changes.sh`.
- Part 2: create `web/lib/session/guest-store.ts`, `guest-store.test.ts`, `web/app/session/session-run.tsx`, `web/e2e/guest-session.spec.ts`. Change `web/lib/report/store.ts`, `run-report.ts`, `run-report.test.ts`, `web/app/report/report-client.tsx`, `web/app/session/session-client.tsx`, `session-client.test.tsx`, `web/e2e/report-flow.spec.ts`.
- Part 3: change `api/src/premove/profile/router.py`, `api/src/premove/sessions/schemas.py`, `api/tests/test_guest_upload.py`, `openapi.json` and `packages/api-client/src/schema.d.ts` (generated), `web/app/page.tsx`. Create `web/lib/session/guest-upload.ts`, `guest-upload.test.ts`, `web/app/guest-upload.tsx`, `guest-upload.test.tsx`, `web/e2e/guest-upload.spec.ts`.
- Each part: the docs below, HANDOFF.md, `docs/process/session-log.md`.

## Tests (written first for chess logic)
- Chess logic first: the golden cases and `test_guest_golden_sessions` (part 1 step 3) come before the TS port. `guest-plan.test.ts` and `guest-moves.test.ts` come before their modules.
- Part 1: `uv run pytest -q --tb=short -p no:cacheprovider --basetemp <job tmp> api/tests/test_session_compose.py`, `npx vitest run lib/session/guest-plan lib/session/guest-moves` in web.
- Part 2: `npx vitest run lib/session app/session lib/report` in web. Playwright `guest-session.spec.ts` and `report-flow.spec.ts` run in CI.
- Part 3: `uv run pytest -q --tb=short -p no:cacheprovider --basetemp <job tmp> api/tests/test_guest_upload.py`, `npx vitest run lib/session/guest-upload app/guest-upload`. Playwright `guest-upload.spec.ts` in CI.
- Every part: `npm run typecheck -w @premove/web`, `npm run lint -w @premove/web`, `npm run format:check -w @premove/web`. Part 3 adds `uv run ruff check`, `uv run mypy` on the API.

## Done means (each check has a command and its expected result)
- Part 1: the pytest and vitest commands above pass. Both read the same `guest_sessions.json`. Editing one expected item by hand fails both (checked once locally, then reverted).
- Part 1: `git diff --stat main` shows no change under `api/src/`.
- Part 2: the vitest command passes. `session-client.test.tsx` old cases pass unchanged after the refactor commit.
- Part 2: CI e2e passes: a guest session plays to the end screen and the record reads `completed`.
- Part 3: the pytest command passes, including the 6 new tests. CI e2e passes: sign-in uploads once (201), a reload sends nothing.
- Every part: typecheck, lint and format:check clean. CI green on the PR.

## Docs (what this change updates: docstrings, reference, how-to, ADR, README, glossary)
- `docs/product/phase-d-decisions.md`: a "Guest session (D5 guest)" subsection, one block per part. Rules: planner subset, newest 20 games, no close, rebuild rule, IndexedDB record, upload states.
- `docs/reference/schema-v1.md` `guest_uploads` (part 3): the attempt fields. Replace "Session D5 turns the attempts into rows" with the decision 2 outcome.
- `ARCHITECTURE.md`: rows for `guest-plan`, `guest-moves`, `guest-store`, `guest-upload`, `session-run`.
- `docs/reference/glossary.md`: "Guest session" (the first session, built and kept in the browser).
- `packages/chess-core/fixtures/README.md` is not touched. A comment at the top of `guest-plan.test.ts` and the Python test names the shared file.
- `docs/product/design-notes.md`: one line per part. Lessons in CLAUDE.md if any.

## Decisions for Shrish (plain language: options, recommendation, why)
1. **No close item in the guest session.** The Python planner gives a brand-new user no close item, since it needs a solved item or a puzzle, and a guest has neither.
   - Option A (recommended): match Python. The session ends on the last core item. The golden file stays identical for both ports.
   - Option B: a guest-only close that replays the warm-up when it was solved. It breaks parity and adds a rule only the browser has.
2. **Attempts stay JSONB at upload. Turning them into `items` and `attempts` rows waits.** An `items` row needs a `games` row. A new user's games are not imported at sign-in yet (the nightly sync or the D3 follow-up does that). An `attempts` row needs a `sessions` row, and the guest's day may collide with today's session.
   - Option A (recommended): store `game_id`, `ply`, `kind` and `role` now, so a later task can convert them. Add "convert guest attempts after the first import" to the D3 follow-up row.
   - Option B: convert at upload. It needs an import inside the sign-in request and a synthetic session row. That is a larger task than this row.
3. **Guest length is 10 minutes.** A guest has no setup. Option: 5 minutes. Recommend 10, the default and the size the product promises.
4. **Shared fixture lives in `api/tests/fixtures/sessions/`.** The web test reads it by relative path, and the CI filter runs the web job on a change. Option: `packages/chess-core/fixtures/`. Recommend `api/tests`: the planner is not chess-core, and its golden fixture already lives there.
5. **Guest e2e seeds IndexedDB instead of running a full report.** Seeded items use stored moves only, as `session.spec.ts` does, so engine variance cannot fail the spec. `report-flow.spec.ts` still checks the link. Recommend seeding.

## Risks and things out of scope
- Two planner ports can drift. The shared golden file and the CI filter guard it. A new server-only rule (puzzles, focus) needs no TS change.
- `_arrange` tries every order. Python's permutation order must be ported exactly, or ties pick a different order. The golden cases include a tie.
- Sort order: Python sorts UUIDs, the browser sorts Lichess ids. Both use plain string order on the browser side, and the fixture uses lowercase UUIDs, where string and UUID order agree.
- Which-blunder items may drop in the browser when the played move ranks in the top 2. The player already handles it as a skipped attempt with `time_ms = 0`.
- The visitor may analyze another player's games. The upload then gets 422 and stays on the device. Stated on the home page.
- IndexedDB version 2 upgrade: a v1 database must keep its reports. Covered by the `onupgradeneeded` rule and the report-flow spec.
- Out of scope: converting attempts to rows (decision 2), puzzles for guests, push permission (D6), browser import (D3 follow-up), styling.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- None. IndexedDB stays raw `indexedDB`, as in `web/lib/report/store.ts`. No `fake-indexeddb`: pure functions carry the unit tests and Playwright covers the I/O.

## Review (Cowork, 2026-11-27)

Verdict: approved with changes. The three sequential parts, the shared golden file read by both ports, the deterministic guest plan, the refactor before the guest branch, and the seeded e2e are right. One product rule needs changing: the first session must end on a win.

### Required changes
1. Guest close item (replaces Decision 1). The guest session is the first session a visitor ever plays, so "end on a win" matters most here. Without a close item it can end on a miss.
   - Keep `planGuest` identical to Python, so the golden file stays shared.
   - Add `withGuestClose(items)` in `guest-plan.ts`, applied in the report hook after `planGuest`. It appends a replay of the warm-up position with role `close`, the same kind, and item id `${gameId}:${ply}:${kind}:close`.
   - The close rules already in the player then apply: no skip, a wrong move counts as a hint, and the last action is a correct move.
   - No warm-up means no close.
   - Tests: a close item follows the core, and its id differs from the warm-up id. An empty plan stays empty.
   - Part 3: the upload `role` accepts `close`.
2. Decision 2 follow-up. Add "convert guest attempts to rows after the first import" to the D3 follow-up row in phase-d-decisions, with the fields part 3 stores.

### Decisions
1. Superseded by required change 1.
2. Accepted: keep attempts as JSONB with `game_id`, `ply`, `kind` and `role`.
3. Accepted: 10 minutes.
4. Accepted: the shared fixture stays in `api/tests/fixtures/sessions/`.
5. Accepted: seed IndexedDB in the guest e2e.
