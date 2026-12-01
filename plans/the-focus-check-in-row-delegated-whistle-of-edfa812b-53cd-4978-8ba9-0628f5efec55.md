# Focus check-in

- Status: in progress, PR 1 done (step 11 of PR 1, PR #120)
- Session: Focus check-in (phase-d-decisions.md session plan row, coach-and-scale-design.md sections 2, 3 and 4)
- Task: `user_focus` table, the check-in state machine (propose, ask, confirm) from engine facts and templates, the weekly proposal, and the planner reading the agreed focus
- Branch: three sequential PRs, each from main after the previous one merges: `feat/focus-check-in`, `feat/focus-check-in-api`, `feat/focus-check-in-web`
- Date: 2026-12-01

## Context

The planner already takes `PlannerInput.focus` (D4 part 3a-1). `store.load_inputs` always passes None, because no table holds a focus (`api/src/premove/sessions/store.py:84`). The coach loop (coach-and-scale-design.md section 2) needs the Propose and Agree steps. The coach names one weakness with evidence, offers a 7-day focus, and the user accepts, picks another, or names their own. Today's unstarted session then rebuilds with it (section 5.2 step 3).

Handoff summary:
- Stopped after Concept cards PR 2 (#119). CI green, waits for merge.
- No failing tests. Issues log has the PR 2 lines.
- Coach eval v2 test runs are not at 100. PR 3b `feat/coach-eval-card` waits. The freeze rule holds until then.
- Next step: this row, once #119 merges. This plan branches from main after that.

## Goal
- A user sees one proposal with evidence from their own analyzed games, and agrees in two taps.
- The agreed focus lasts 7 local days. The planner reads it the same day.
- Every sentence comes from a fixed template filled with counts from stored engine facts. No LLM call anywhere.

## Design

### Where the facts come from
- The proposal reads the owner's analyzed moves of the newest 20 analyzed games. That is the existing `_moves` query in `store.py`, exposed as `recent_moves(conn, user_id)`. The used and solved filters of `load_inputs` do not apply. Evidence is about games, not items.
- Each move is counted with the existing source rules in `api/src/premove/sessions/candidates.py`: `conversion_misses`, `better_moves`, `which_blunders`, `anything_here`. These are the four `Focus` kinds, so the count matches what the focus trains.
- Per kind: `misses` (count) and `lost` (sum of the mover's win-chance drop, `premove_chess.mover_drop`, already used in `candidates._drop`).
- Ranking: `lost` descending. Ties use the own-game round order: conversion, better move, which blunder, anything here. A kind needs `MIN_MISSES = 2` to be proposed. Ranking by `lost` keeps inaccuracy-heavy kinds (anything here) from winning on count alone. See Decision 2.

### The state machine
Pure Python in `api/src/premove/focus/checkin.py`. States and turns:

| State | Turn text (template) | User actions | Next |
|---|---|---|---|
| `propose` | Evidence for the top kind, then the offer: "Train conversion for 7 days?" | Yes, Other options | `confirm`, `ask` |
| `ask` | "Pick one for the next 7 days." Ranked proposals with their evidence, then the four focus labels | Pick one | `confirm` |
| `confirm` | "Focus set: Convert winning positions, until Mon Dec 8." | Done | end |

- No proposal (fewer than 2 misses in every kind, or no analyzed games) starts in `ask`. Its turn text says "No clear pattern in your last 20 games." or "Analyze a few games first." The four labels still show, so the user can name their own focus.
- "Names their own goal" maps to one of the four kinds. Free text needs the LLM, so it waits.
- The server computes `propose` and `ask` in one answer. The web reducer only moves between them. The server writes on `confirm` and returns the confirm text.
- Source on save is derived by the server, never sent: `proposed` (the top kind), `alternative` (another ranked kind), or `chosen` (a kind with no proposal).

### Templates
`api/src/premove/focus/templates.py`. One label, one evidence sentence and one offer per kind. Singular and plural forms. Cowork reviews the wording. Draft:

| Kind | Label | Evidence (n, games) |
|---|---|---|
| conversion | Convert winning positions | In your last {games} games, {n} winning or drawn positions slipped away. |
| better_move | Find forcing moves | In your last {games} games, a check, capture or promotion was better than your move {n} times. |
| which_blunder | Spot blunders before you play | In your last {games} games, you blundered {n} times. |
| anything_here | Find quiet moves | In your last {games} games, a quiet move was best and you missed it {n} times. |

Dates format as `f"{d:%a} {d:%b} {d.day}"`. `%-d` fails on Windows.

### Weekly and due
- A focus row covers `starts_on` (the user's local today) to `ends_on = starts_on + 6`.
- Active focus for a day: the newest row by `agreed_at` with `starts_on <= day <= ends_on`. A change mid-week adds a row and starts a new 7 days. Old rows stay as history for the D7 transfer check.
- Due: no active focus today. The check-in page shows it. The home link reads "Weekly check-in" when due, else "Focus: {label}". A Monday push waits for D7's recap job.

### The planner reads it
- `load_inputs` runs a 7th query for the active focus of `day` and passes it to `PlannerInput.focus` and to `puzzle_themes(moves, focus)`.
- Stale rule: `_read_statement` in `today.py` also marks an unstarted row stale when a `user_focus` row of the user has `agreed_at > sessions.created_at`. A started session never changes.
- `PUT /focus` drops the today cache in a background task after the commit, as the progress routes do.

### Freeze rule
- No edit to `premove_chess/coach_facts.py`, `premove_chess/coach_check.py`, `ml/src/premove_ml/coach_*.py` or `api/src/premove/coach/*`. The new code lives in `api/src/premove/focus/` and imports none of them.

## Steps (in order, with file paths)

### PR 1, `feat/focus-check-in`: table, proposal, planner reads the focus (about 300 lines without tests)
1. Tests first: `api/tests/test_focus_proposal.py` (pure, uses `api/tests/session_builders.py` `row`).
2. `api/src/premove/focus/__init__.py`, `proposal.py`: `KindEvidence` (kind, misses, lost), `evidence(moves) -> list[KindEvidence]`, `rank(evidence) -> list[KindEvidence]`, `MIN_MISSES`.
3. `api/src/premove/focus/templates.py`: `LABELS`, `evidence_text(kind, n, games)`, `offer_text(kind)`, `confirm_text(kind, ends_on)`, the no-proposal lines.
4. `api/src/premove/focus/checkin.py`: `CheckIn` (state, games, proposals, choices, texts) and `check_in(moves, games) -> CheckIn`. Pure.
5. Model `UserFocus` in `api/src/premove/db/models.py`: `id` uuidv7, `user_id` FK cascade, `focus` text, `source` text, `misses` int, `starts_on` date, `ends_on` date, `agreed_at` timestamptz default now. Checks: `focus_known`, `source_known`, `misses_not_negative`, `ends_after_starts`. Index `ix_user_focus_user_agreed` on `(user_id, agreed_at)`.
6. Migration via `uv run alembic revision --autogenerate -m "user focus"`, checks added by hand, CR stripped, ruff format. Round trip down and up.
7. `api/tests/test_schema_focus.py`: one test per check, one field broken per test (lesson: Postgres checks constraints by name order).
8. `store.py`: `recent_moves` (rename of `_moves`, callers updated), `active_focus(conn, user_id, day)`, `load_inputs` passes the focus. Docstring says seven queries.
9. `today.py` `_read_statement`: the focus clause in `stale`.
10. Tests in `api/tests/test_session_store.py` (active focus picked, newest wins, expired ignored) and `api/tests/test_sessions_today.py` (a focus agreed after build rebuilds an unstarted session, a started one stays). Check the stale query plan still uses `ix_games_analyzed`.
11. Docs step. Push, open PR, CI green, /handoff.

### PR 2, `feat/focus-check-in-api`: routes and client (about 200 lines without tests)
1. Tests first: `api/tests/test_focus_routes.py`.
2. `api/src/premove/focus/schemas.py`: `FocusOption`, `FocusProposal`, `ActiveFocus`, `CheckInAnswer`, `FocusBody`, `FocusSaved`. Names unique across modules (lesson: same-named models get module-path OpenAPI names).
3. `api/src/premove/focus/router.py`:
   - `GET /focus/check-in`: needs auth. Reads timezone (409 "Setup not done" without settings, as today), `recent_moves`, the active focus. Returns `CheckInAnswer`: `active`, `due`, `state`, `text`, `proposals`, `choices`.
   - `PUT /focus`: needs auth. Body `{focus}`. Recomputes the ranking to derive `source` and `misses`, inserts one row, returns `FocusSaved` with `confirm` text. Background `cache.drop`.
4. Register the router in `api/src/premove/main.py`. Define every route before `include_router` runs (lesson: FastAPI copies routes at call time).
5. Regenerate the client: `uv run python -m premove.openapi_export packages/api-client/openapi.json`, then `npm run generate -w @premove/api-client`.
6. Docs step. Push, open PR, CI green, /handoff.

### PR 3, `feat/focus-check-in-web`: check-in page (about 250 lines without tests)
1. Tests first: `web/lib/focus/check-in.test.ts` for the reducer.
2. `web/lib/focus/api.ts`: `getCheckIn`, `saveFocus`. `web/lib/focus/check-in.ts`: pure reducer. Phases `loading`, `propose`, `ask`, `saving`, `confirmed`, `error`. An action that does not fit the phase changes nothing, as in `web/lib/session/player.ts`.
3. `web/app/focus/page.tsx` and `focus-client.tsx` (`FocusClient`): signed out, setup not done, load error with Try again, then the turns. Test ids on each turn.
4. `web/app/page.tsx`: one link to `/focus`, "Weekly check-in" when due, else "Focus: {label}".
5. `web/app/focus/focus-client.test.tsx`, and `web/e2e/focus.spec.ts`: propose, Yes, confirm line, then `/session` is requested again (mocked API).
6. Docs step. Push, open PR, CI green, /handoff.

The last steps of each PR: push the branch, open the PR, confirm CI is green, run /handoff. /handoff comes before merge review.

## Files to create or change
- PR 1: `api/src/premove/focus/{__init__,proposal,templates,checkin}.py`, `api/src/premove/db/models.py`, `api/migrations/versions/<new>_user_focus.py`, `api/src/premove/sessions/store.py`, `api/src/premove/sessions/today.py`, tests `test_focus_proposal.py`, `test_schema_focus.py`, `test_session_store.py`, `test_sessions_today.py`, `test_migrations.py` if it lists heads.
- PR 2: `api/src/premove/focus/{schemas,router}.py`, `api/src/premove/main.py`, `packages/api-client/openapi.json`, `packages/api-client/src/schema.d.ts`, `api/tests/test_focus_routes.py`.
- PR 3: `web/lib/focus/{api,check-in}.ts` and tests, `web/app/focus/{page,focus-client}.tsx` and test, `web/app/page.tsx`, `web/app/page.test.tsx`, `web/e2e/focus.spec.ts`.

## Tests (written first for chess logic)
- `test_focus_proposal.py`: each kind counted with the candidates rules. A conversion miss counts once, never as better move or anything here. `lost` sums the mover's drop. Ranking by `lost`, ties by round order. Fewer than 2 misses drops the kind. No moves gives no proposal.
- `check_in`: top proposal gives `propose` with evidence and offer text. No proposal gives `ask` with the right line. Singular and plural text. The confirm date format.
- `test_schema_focus.py`: unknown focus, unknown source, negative misses, `ends_on < starts_on` each fail.
- Store: active focus for a day, newest row wins, an expired row and another user's row are ignored, `load_inputs` carries the focus.
- Today: agreed after build rebuilds an unstarted row. A started row stays. Golden session unchanged with no focus row.
- Routes: 401 signed out, 409 without settings, `due` true and false, source `proposed`, `alternative`, `chosen`, 422 on an unknown focus, cache dropped after PUT.
- Web: reducer phases and ignored actions. Client renders each turn. E2E plays propose to confirm.

## Done means (each check has a command and its expected result)
- PR 1 and 2: `uv run pytest -q --tb=short -p no:cacheprovider api/tests` passes. `uv run mypy api/src api/tests` clean. `uv run ruff check` clean. `uv run alembic downgrade -1 && uv run alembic upgrade head` succeeds.
- PR 2: `git diff --exit-code -- packages/api-client` exits 0 after regeneration.
- PR 3: `npm run test -w @premove/web`, `lint`, `typecheck`, `format:check` pass. E2E runs in CI.
- Row done: `GET /sessions/today` after `PUT /focus` returns core items of the agreed kind first (route test in PR 2).

## Docs (what this change updates)
- `docs/reference/schema-v1.md`: `user_focus` table and checks (PR 1).
- `docs/product/phase-d-decisions.md`: a "Focus check-in" section with the rules above, and one done line per PR. The session plan row is marked done after PR 3.
- `docs/reference/glossary.md`: "Check-in", "Focus proposal". The "Focus" row names `user_focus`.
- `ARCHITECTURE.md`: `api/src/premove/focus/` row (PR 1), `web/app/focus/` row (PR 3).
- `docs/product/design-notes.md`: one dated line per PR for review changes.

## Decisions for Shrish (plain language: options, recommendation, why)
1. Table: new `user_focus` (recommended) or reuse the unused `plans` table (`focus_skills`, `focus_cue`). The row names `user_focus`. `plans` is the hidden planner's weekly plan, keyed by Monday. The agreed focus starts any day, so it needs its own row.
2. Ranking the proposal: by win chance lost (recommended) or by count. Count favors "anything here", which includes every inaccuracy. Lost points match the design note "points lost x improvability". The evidence sentence still shows the count, which is easier to read.
3. Evidence window: newest 20 analyzed games (recommended) or games of the last 7 days. The 20-game query exists and gives evidence to users who play rarely. The text says "in your last N games", so it stays true.
4. "Name your own goal": the four focus kinds only (recommended). Free text needs the LLM to map it, and this row allows no free LLM text.

## Risks and things out of scope
- Out of scope: Monday push or recap card (D7), the transfer measure and "a flat measure changes the method" (D7), Socratic prompts beyond D5, LLM phrasing of check-in turns, focus kinds beyond the four, styling (Phase F).
- `which_blunder` and the other kinds can count the same blunder. Each proposal shows one kind, so the user never sees a double count in one sentence.
- The focus themes are still a first guess (phase-d decision). D7 measures them.
- A user who changes focus often rebuilds today's unstarted session each time. That costs one build per change, the same as an upload. Accepted.
- PR 1 line count: about 300 by estimate. If it passes 400, the store and today change splits into its own PR from main after PR 1 merges.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- None. New folders are `api/src/premove/focus/`, `web/lib/focus/` and `web/app/focus/`, inside existing top-level folders.

## Review (Cowork, 2026-12-01)

Verdict: approve with 1 required change. Checklist items 1 to 11 pass. Three sequential PRs, each under 400 lines. No new dependency. No LLM text anywhere, and the freeze rule holds. The evidence uses the same source rules as the items, so the proposal trains what it describes.

### Required change
1. Keep the home page light. The home link only needs "due" and the active label, but `GET /focus/check-in` loads 20 games of moves and ranks them. Every app open would pay for that.
   - PR 2 adds `GET /focus`: the active focus (kind, label, ends_on) and `due`. One indexed query, no moves.
   - The home page calls `GET /focus`. Only the `/focus` page calls `GET /focus/check-in`.
   - Tests: `GET /focus` returns `due` true with no active row, and the label with one. It runs one query (assert with a query counter or by not loading moves).

### Wording (templates)
- Keep every evidence line factual and calm, per "never nag". The drafts pass. One edit: which_blunder evidence becomes "In your last {games} games, {n} of your moves were blunders." It names moves, not the person.
- Shrish reviews the final template strings in the PR 1 diff.

### Decisions for Shrish
1. New `user_focus` table: agree.
2. Rank by win chance lost, show the count in the text: agree.
3. Newest 20 analyzed games: agree.
4. The four kinds only, no free text: agree.
