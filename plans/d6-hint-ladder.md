# D6 Hint ladder

Design queue row D6 (`plans/design-queue.md`, evidence section #hints). Branch `feat/hint-ladder`.

## Goal

"Show a hint" becomes 3 steps: a coach question, then marked squares, then the move. The move unlocks after one try. Items solved at step 3 return later in the week.

## What exists

- `web/lib/session/hints.ts` builds 3 hint texts: a question from engine facts, a question about the piece to move, and the engine line.
- `web/lib/session/player.ts` counts `hintsUsed` from 0 to 3. One "Hint" button raises it with no lock.
- Each attempt already stores `hints_used` (0 to 3, a check constraint). That is the step reached. No migration is needed to log it.
- The planner reuses solved items only as the close item: correct attempts, oldest solve first. A solve after a hint is never correct, so a step-3 item never comes back.

## Rules

- Step 1, the coach question: the current `hint1`. It reads engine facts only: the opponent's threat from the null-move search, else a forcing best move, else the least active piece. No LLM call. The coach is not wired into the session yet (D1).
- Step 2, marked squares: the board marks the square of the piece to move. When step 1 found a threat in this position, it also marks the square the threat lands on. The text names both squares, so screen readers get the same facts.
- Step 3, the move: the board marks the move's from and to squares. The text shows the engine line, as now.
- Lock: step 3 needs one wrong try after step 2 appeared. Until then the button reads "Show the move", is disabled and says "Try one move first."
- On the close item a wrong move still raises the step by one (rule 11). That raise also counts as reaching the step, so the lock starts again from there.
- Skip stays open at every step. The curriculum keeps skip-to-answer optional.
- Step reached is `hints_used` in the attempt body. Nothing new is logged.
- Return rule: an item whose newest attempt was finished at step 3 (`hints_used` 3, not skipped) returns 3 or more days after that attempt. "Later in the week" means 3 days: it skips the next 2 sessions and lands in the same week for a Monday or Tuesday miss.
- One return item per session, the oldest step-3 attempt first, ties by item id. It takes a core slot, role `core`, kind `review`. A new attempt on it ends the return. Solved at step 3 again, it returns again.
- The day count uses the attempt's UTC date. It may be off by one day for users far from UTC. The rule needs no exact day.
- Guests are left out. A guest session has no history to return.

## API

- `api/src/premove/sessions/returns.py`, pure: `LastAttempt`, `RETURN_AFTER_DAYS = 3`, `MOVE_STEP = 3`, `due_returns(last, day)`. It gives `SolvedItem` rows, oldest first.
- `types.py`: `PlannerInput.returning: tuple[SolvedItem, ...] = ()`.
- `compose.py`: `_Planner.returning_item()` claims the first return item. It takes one regular core slot before the puzzles. Own-game slots stay as now.
- `store.py`: `_step_3_attempts(conn, user_id)`. The newest attempt per item (`DISTINCT ON`), with `hints_used = 3` only. `load_inputs` passes them through `due_returns`. It now runs 8 queries.
- `db/models.py`: the `hints_used` comment names the steps. No schema change.
- No new route. No OpenAPI change, so no client regeneration.

## Web

- `web/lib/session/hints.ts`: `hint2` names the marked squares. New `hintSquares(target, step, threat)` gives the squares to mark.
- `web/lib/session/player.ts`: `PlayerState.stepTries`, the wrong tries when step 2 appeared. New `moveLocked(state)`: true at step 2 before one wrong try. `onHint` follows it. `markedSquares(state)` for the board.
- `web/app/session/board.tsx`: a `hinted` prop sets `data-hint` on those squares. The square label adds ", marked".
- `web/app/globals.css`: a static purple inset outline for `data-hint`. No motion, so reduced motion needs nothing.
- `web/app/session/item-player.tsx`: the button label follows the step: "Show a hint", "Mark the squares", "Show the move". Locked, it is disabled with the "Try one move first." line.
- `web/e2e/session.spec.ts`: the button name becomes "Show a hint".

## Tests (first)

- `api/tests/test_session_returns.py`, pure, written before the code: a step-3 solve 3 days back is due, 2 days back is not, step 2 is not, a skip is not, oldest first with ties by item id.
- `api/tests/test_session_compose.py`: a return item sits in the core with role `core` and kind `review`. Only one per session. The 5-minute session keeps 2 core items. A return item already in the session is not used twice.
- `api/tests/test_session_store.py` (database, CI): the newest attempt decides, another user's attempts do not count, `load_inputs` runs 8 queries.
- `web/lib/session/player.test.ts`: step 3 is locked until one wrong try after step 2 (the "done means" test). The close item rule. A try before step 2 does not unlock step 3. Marked squares per step.
- `web/lib/session/hints.test.ts`: `hint2` text with and without a threat. `hintSquares` per step.
- `web/app/session/item-player.test.tsx`: labels per step, the disabled "Show the move" button and its line.
- `web/app/session/board.test.tsx`: `data-hint` and the label on marked squares.

## Dependencies

None.

## Size

About 70 API code lines and 110 web code lines, plus about 250 test lines and docs. One PR.

## Checks

- `uv run ruff format --check api`, `uv run ruff check api`, `uv run mypy api/src` pass.
- `uv run pytest -q --tb=short -p no:cacheprovider api/tests/test_session_returns.py api/tests/test_session_compose.py` passes. Database tests run in CI. Docker stays off: the desktop app is open.
- In `web/`: `npm run typecheck`, `npm run lint`, `npm run format:check` and `npx vitest run lib/session app/session` pass.

## Docs

- `ARCHITECTURE.md`: the sessions row names `returns` and 8 queries.
- `docs/reference/glossary.md`: a "Hint ladder" row and a "Return item" row.
- `docs/product/design-notes.md`: one dated line.
- `docs/process/session-log.md`: one line.
- `plans/design-queue.md`: the D6 row taken, then the result.

## Self-review (docs/process/review-checklist.md, plan review)

1. Scope: pass. Only the D6 row. D1 coach text and D11 ghost stay out.
2. Fixed decisions: pass. The engine and board facts write every hint. No LLM.
3. Dependencies: pass. None.
4. License: pass. No GPL code. Our own board and CSS.
5. Security: pass. No new route. The planner reads only the caller's attempts. No client database access.
6. Tests: pass. Named above. The lock and the return rule are tested before the code.
7. Done means: pass. The lock test and the existing `hints_used` field meet the row. Each check has a command.
8. Size: pass. About 180 code lines.
9. No speculative code: pass. One return delay, one item per session. No scheduler table.
10. Plain language: pass. Choices are listed below. One decision is open for Shrish.
11. Docs: pass. Listed above.

## Choices made

- No migration. `hints_used` already is the step reached.
- Step 3 unlocks after a wrong try made after step 2, not any try. A try before the marks does not use them.
- The return item has role `core`, not a new role. A new role needs a migration of the `item_roles` check. The user sees no "back again" label for now.
- 3 days for "later in the week".

## Decisions for Shrish

- Label the return item on screen ("You saw the move on Monday")? Options: (a) no label (built), (b) a `returning` role with a migration and a label. Recommendation: (a) until D11 ghost moves need the same flag. Then build both together.

## Status

Built on `feat/hint-ladder`. Local checks: ruff, mypy (whole config), the pure returns and compose tests. Database tests in `test_session_store.py` run in CI. Docker stayed off. Web checks are listed in the PR. No screenshots: no local dev server.
