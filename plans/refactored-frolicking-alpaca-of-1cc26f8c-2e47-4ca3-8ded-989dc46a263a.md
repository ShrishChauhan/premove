# D5 session player: split plan, with part 1 in detail

- Status: approved with changes (Cowork, 2026-11-24). Part 1 built
- Session: D5 part 1 of 4 (plan covers all four parts)
- Task: Session player per docs/product/roadmap.md, phase-d-decisions.md (D5 row, hint ladder) and coach-and-scale-design.md (sections 3, 6 and 7)
- Branch: feat/session-player-api (part 1). Later parts: feat/session-player-logic, feat/session-player-board, feat/session-player-screen
- Date: 2026-11-24

## Context (pickup summary)
- Stopped at: D4 part 3b-2 merged as #82 (`ffca5f9` on main). `GET /sessions/today` builds on open, rebuilds stale unstarted rows, and caches in Valkey.
- Open problem from 3b: the cache shows `scheduled` until a session start drops `session-today:{user_id}`. D5 must drop it.
- Open problem from 3b: the client order after the import and analysis. Decided below.
- The D3 follow-up (browser import on open) is listed before D5 in coach-and-scale-design.md section 7. It is not built. D5 does not need it: the nightly sync and analyze-on-open still feed games. Noted under Risks.
- Next step: D5 in four PRs. Part 1 is the API: start, attempts, complete, cache drops.

## Goal
- A signed-in user opens `/session`, plays today's items on a plain board, and the attempts land in `attempts`.
- Inside each item: a clock, a hint ladder that asks before it tells, "why not my move", skip, and a "why" check on critical positions.
- The session ends on a win and shows one focus for the next real game.
- No LLM. Every hint, choice and focus line is a template filled from engine facts.

## Scope decisions (asked in the pickup)

1. Client order after import and analysis: **show the built session now, rebuild on the next open.**
   - `/session` calls `GET /sessions/today` once on open and plays what it gets.
   - Leaving the home page stops analysis today (analyze-on-open aborts on unmount). Pending games stay pending and run on the next home open.
   - The next open after an upload rebuilds an unstarted session (3b stale rule), and the upload already dropped the cache.
   - Empty case: `/session` says nothing is ready yet and links to home, where analysis runs. Empty is not saved or cached, so the next open builds.
   - Why not "wait, then call again": it makes the user wait on engine work before a 10-minute habit, and it can swap items under them. The planner reads only the newest 20 games, so one day of delay costs little.
2. "Concept met" cards: **move to the Concept cards session.** They need the `concepts` table and verified card text. D5 has no content to show, and a hook now is code for a later need.
3. Guest first session: **move to a new session "D5 guest" right after D5.** It needs a browser port of the planner subset, IndexedDB storage and the attempts path of `POST /guest-upload`. That is its own 600-line PR. It must land before D6, since D6 asks for push after the first session.

## PR split (about 600 lines each, in order)

| Part | Branch | Content | Est. lines |
|---|---|---|---|
| 1 | feat/session-player-api | Migration (`attempts.skipped`, one attempt per item per session). `POST /sessions/{id}/start`, `POST /sessions/{id}/attempts`, `POST /sessions/{id}/complete`. Cache drop on start and complete. Rating estimate skips skipped attempts. Client regen. API tests | 550 |
| 2 | feat/session-player-logic | Pure TypeScript in `web/lib/session/`, tests first: null-move FEN, move judge, puzzle line stepping, hint ladder templates, "why" facts and choices, which-blunder choices, next-game focus | 600 |
| 3 | feat/session-player-board | Plain board (8x8 grid of buttons, promotion picker), item player reducer, per-item clock, engine adapter for one position, "why not my move" stepper. Vitest component tests | 600 |
| 4 | feat/session-player-screen | `/session` page, home link, start call, attempt saves, which-blunder and why-check screens, end screen with next-game focus. Playwright full session with a mocked API. Docs | 600 |

Parts 2 and 3 need no API change, so part 2 can start once part 1 is reviewed.

## Player rules (all parts; Cowork please check these)
- One attempt row per item, written when the item ends (solved or skipped). `correct` means the first move tried was right and hint 3 was not shown. `hints_used` is 0 to 3. `time_ms` is the item clock.
- Clock per item: counts up from the item's first frame, shown as m:ss. No time limit. It pauses while the tab is hidden.
- Correct move, own-game items: the solution move, or any move whose win chance is within `INACCURACY_DROP` (5 points) of the best. The engine checks it after the move.
- Correct move, puzzles: the stored line. On the last move any checkmate counts, as on Lichess. The opponent's replies play themselves.
- Which blunder: the choices are the played move (the solution) plus the engine's top 2 moves, from one MultiPV 3 search in the browser. Duplicates drop.
- Hint ladder, questions first:
  - Hint 1 asks a question from facts: "What does your opponent threaten?" when a null-move search finds a threat worth 2 pawns or mate. Otherwise "Which checks and captures do you have?" for a forcing best move, else "Which of your pieces does the least?".
  - Hint 2 names the piece to move as a question: "What can your knight on f3 do?".
  - Hint 3 shows the engine line in SAN. The user then plays the move.
- "Why not my move": after a wrong move the engine searches the position after it. The player steps the refutation line one move per tap, from the browser. Then the user retries.
- "Why" check: after a correct first move on a position whose `criticality` (chess-core) is `critical` or `obvious`. Three choices. One true fact from the best line, two false ones from this list: gives mate, wins material (2 pawns or more within 6 plies, `PIECE_VALUES`), stops a threat (the null-move threat exists before and is gone after), promotes. No true fact means no check. The answer is not saved in D5.
- Skip: any item except the close item. Saves an attempt with `skipped = true`, `correct = false`.
- End on a win: the close item (a solved item) cannot be skipped. A wrong move there runs the ladder until the user plays the move. So the last action is always a correct move.
- Next-game focus: one sentence from a fixed table keyed by the kind with the most misses this session. Ties and no misses use the warm-up kind.

## Steps (part 1, in order, with file paths)
1. `git switch main && git pull --ff-only`, then `git switch -c feat/session-player-api`.
2. Tests first, `api/tests/test_session_progress.py` (failing). Cases listed under Tests.
3. Migration. `uv run alembic revision --autogenerate -m "attempts skipped and one per item"` in `api/`. Down revision `f4b8c2d6e913`. Strip CR, then `ruff format`. Add by hand:
   - `attempts.skipped boolean NOT NULL DEFAULT false`.
   - Check `skipped_not_correct`: `NOT (skipped AND correct)`.
   - Unique `(session_id, item_id)` as `uq_attempts_session_id_item_id`. Retries then insert nothing.
   - Mirror all three in `api/src/premove/db/models.py` `Attempt`.
4. `api/src/premove/sessions/progress.py` (new):
   - `start_session(db, user_id, session_id) -> str`: `UPDATE ... SET status='started' WHERE id, user_id, status='scheduled' RETURNING status`. On no row, read the row: missing gives `SessionNotFound`, `started` returns as is (idempotent), `completed` or `missed` gives `WrongStatus`.
   - `save_attempt(db, user_id, session_id, body) -> bool`: the session must belong to the user and be `started`, and `item_id = ANY(item_ids)`. Else `SessionNotFound`, `WrongStatus` or `ItemNotInSession`. `INSERT ... ON CONFLICT (session_id, item_id) DO NOTHING`. Returns whether a row was new.
   - `complete_session(db, user_id, session_id, now)`: needs `started` and one attempt per item (a count against `cardinality(item_ids)`). Sets `completed` and `completed_at`. A second call on a completed row returns as is.
5. `api/src/premove/sessions/schemas.py`: `AttemptBody` (`item_id`, `correct`, `hints_used` 0 to 3, `time_ms` 0 to 3,600,000, `skipped`, a validator that rejects skipped and correct together). `SessionStatus` answer (`session_id`, `status`).
6. `api/src/premove/sessions/router.py`: three `POST` routes. 404, 409 and 422 as above. Start and complete add `cache.drop(user.user_id)` as a background task, the same pattern as `games/router.py` `upload_analysis`. The attempts route returns 201 for a new row and 200 for a repeat.
7. `api/src/premove/sessions/store.py` `_rated_attempts`: add `Attempt.skipped.is_(False)`. A skip says the user chose not to try, so it must not lower the estimate.
8. Regenerate the client per `docs/how-to/regenerate-the-api-client.md`: `uv run python -m premove.openapi_export packages/api-client/openapi.json`, then `npm run generate -w @premove/api-client`.
9. Run the checks under "Done means". Stop Docker after.
10. Docs (see Docs).
11. Commit. Push `feat/session-player-api`, open the PR, confirm CI is green, run /handoff. /handoff comes before merge review.

## Files to create or change (part 1)
- New: `api/migrations/versions/<rev>_attempts_skipped_and_one_per_item.py`, `api/src/premove/sessions/progress.py`, `api/tests/test_session_progress.py`
- Change: `api/src/premove/db/models.py`, `api/src/premove/sessions/schemas.py`, `api/src/premove/sessions/router.py`, `api/src/premove/sessions/store.py`, `api/tests/test_session_store.py` (skip case), `packages/api-client/openapi.json`, `packages/api-client/src/schema.d.ts`, `docs/product/phase-d-decisions.md`, `ARCHITECTURE.md`

Parts 2 to 4, for scale (each gets its own pickup plan):
- Part 2: `web/lib/session/{null-move,judge,line,hints,why,choices,focus}.ts` and a `.test.ts` beside each.
- Part 3: `web/app/session/board.tsx`, `web/lib/session/player.ts` (reducer), `web/lib/session/clock.ts`, `web/lib/session/engine.ts` (one-position search over `startEngine`), `web/app/session/refutation.tsx`, tests.
- Part 4: `web/app/session/page.tsx`, `web/app/session/session-client.tsx`, `web/lib/session/api.ts`, `web/app/page.tsx` (link), `web/e2e/session.spec.ts`.

## Tests (written first for chess logic)
Part 1, `api/tests/test_session_progress.py`, Docker Postgres, httpx ASGITransport and the `today_cache` fixture:
- start: scheduled to started, cache key dropped. Second start returns started. Another user's session gives 404. Completed gives 409. Signed out gives 401.
- attempts: saved row matches the body. A repeat for the same item returns 200 and keeps one row. An item outside the session gives 422. A scheduled session gives 409. Skipped with correct gives 422.
- complete: with one attempt per item it sets `completed_at`, and the cache key drops. A missing attempt gives 409. A second complete returns completed.
- today after start: `GET /sessions/today` shows `started`, and a later analysis upload does not rebuild it.
- migration: the check rejects skipped and correct together (`test_schema_training.py` style, one field per check test).
- store: a skipped puzzle attempt does not change `rating_estimate` input.
Parts 2 and 3: vitest, tests first for every function in `web/lib/session/`, with FENs that hold both kings.

## Done means (each check has a command and its expected result)
- `uv run pytest api/tests -q -p no:cacheprovider --basetemp <job tmp>` from the repo root: all pass (about 396 plus the new ones), 0 failed.
- `uv run alembic upgrade head` then `uv run alembic downgrade -1` then `upgrade head`: no errors.
- `uv run mypy`, `uv run ruff check`, `uv run ruff format --check`: clean.
- `npm run typecheck -w web`: passes with the regenerated client.
- `git diff --stat main`: about 550 lines or fewer.
- D5 as a whole (part 4): Playwright plays a full session with a mocked API, and the attempt bodies sent match the expected list.

## Docs (what this change updates: docstrings, reference, how-to, ADR, README, glossary)
- `phase-d-decisions.md`: a "Session player" block with the player rules above, and the client-order decision under "Session today". Move the guest first session and "concept met" out of the D5 row into a new "D5 guest" row and the Concept cards row.
- `coach-and-scale-design.md` section 6 and 7: the same two moves, one line each.
- `ARCHITECTURE.md` `sessions` row: `progress` and the three routes.
- Docstrings on every new function. No ADR: no new technology.

## Decisions for Shrish (plain language: options, recommendation, why)
1. Client order: show the built session now and rebuild on the next open (recommended). The other option makes the user wait for analysis before training.
2. "Concept met" cards: move to the Concept cards session (recommended). There are no verified cards to show yet.
3. Guest first session: a new "D5 guest" session right after D5 (recommended). It is a planner port plus storage, too large to share a PR.
4. Skips: save them as attempts with a new `skipped` flag, and leave them out of the rating estimate (recommended). Option: save nothing for a skip. That loses data the later player model needs.
5. Board: a plain grid of buttons, no library (recommended). Click a piece, then a square. Option: `react-chessboard` (MIT) for drag and drop. It adds a dependency and its styling must be undone at the C6b restyle.
6. One attempt row per item, not one per try (recommended). Wrong tries show in `correct` and `hints_used`. One row per try needs a try number and doubles the rows the rating reads.

## Risks and things out of scope
- Out of scope: LLM text, position chat, concept cards, the guest session, push, the focus check-in, saving "why" answers, styling.
- The D3 follow-up (browser import) is still unbuilt. D5 works without it. Its order against D5 changes nothing in this plan.
- Engine time on phones: each item runs one MultiPV 3 search (100,000 nodes), and a wrong move one more. Measure on a real phone in part 3 (lesson: DevTools throttle does not slow workers).
- The 5-point acceptance band for own-game items is a guess. Attempts will show if it is too loose.
- Part 1 alone ships routes no screen calls yet. Part 4 uses them.
- Known race kept from 3b: an open that read the row before a start commits can re-cache `scheduled`. The player then shows a start button for a started session, and a second start is harmless because start is idempotent. The complete drop or the TTL clears the key.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- None. The board is plain buttons. chess.js, Stockfish WASM and `@premove/chess-core` cover moves, the engine and criticality.

## Review (Cowork, 2026-11-24)

Verdict: approved with changes. The four-part split, the API in part 1, idempotent start and attempts, and the cache drops are right. Two rating rules need fixing in part 1. Three notes are for the part 2 plan.

### Required changes (part 1)
1. `correct` for rating means the first move was right with no hint shown. A hint 1 or 2 before the first move makes the attempt `correct = false`, as Lichess counts a hint as a failure. Otherwise every hinted solve raises the rating estimate. Keep `hints_used` as recorded. Add a test.
2. The rating estimate reads only the user's first attempt on each item. The close item replays a solved item, so its repeat solve would raise the estimate on a known answer. `_rated_attempts`: first attempt per `item_id` for the user (`DISTINCT ON (item_id) ... ORDER BY item_id, created_at`), then the newest 20 of those. Keep `load_inputs` at six queries. Add a test with a repeat correct attempt that does not change the input.
3. Docs: record both rules in the "Session player" block.

### Notes for the part 2 plan (no change now)
- Null-move search is illegal when the side to move is in check. Skip the threat hint there and use the next template.
- "Why" check distractors: each false choice must be checked false against this position's facts, not only absent from the best line. Example: "wins material" is not a distractor when a second-best line also wins material.
- Which blunder: if the played move matches one of the engine's top 2 at the deeper search, the item has no blunder. Drop the item, do not show it.

### Decisions
1. Accepted: show the built session now, rebuild on the next open.
2. Accepted: "concept met" cards move to the Concept cards session.
3. Accepted: "D5 guest" right after D5, before D6.
4. Accepted: `skipped` flag, left out of the rating estimate.
5. Accepted: plain button grid. Tap a piece, then a square, which is the normal mobile pattern. No chessground: it is GPL. `react-chessboard` (MIT) stays an option for the C6b restyle.
6. Accepted: one attempt row per item.

### Order
The D3 follow-up (browser import) moves to after D5 guest. It must land before any public traffic, since the nightly sync of all accounts does not scale (coach-and-scale-design 5.3).
