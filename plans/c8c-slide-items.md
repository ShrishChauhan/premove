# Plan: a session item from the worst slide move (c8 PR 4)

- Status: built 2026-12-18. Self-reviewed. Build thread, no Cowork step.
- Source: `plans/research-c8-slow-slides.md`, "On pass", PR 4. Follows `plans/c8b-slides-ts.md` (PR 2).
- Branch: `feat/slide-items` from main.

## Task
- When an imported game has a slow slide, the planner may add one own-game item from it.
- The item is the slide's worst own move: the largest drop between the best move and the played move.
- The item asks for the engine's best move, like every own-game item. It names no concept.
- At most 1 slide item per daily session. A server flag `slide_items_enabled` keeps it off by default.
- Arm `g14/<user>`: slide or control. One `slide_item` event per build with a candidate, in both arms and with the flag off.

## The rule (tests first)
- New pure module `api/src/premove/sessions/slide_items.py`.
- `slide_items(moves)`: each game's owner moves split into runs of consecutive own plies. A missing ply ends a run.
  - Each run becomes `premove_chess.slides.OwnMove` rows: the mover's win chance before the move, and `mover_drop`.
  - `find_slides` finds the slides. Each slide gives its `worst_ply` row.
  - A row whose played move is the best move, or whose drop is 0 or less, gives no item.
  - Kind: `better_move` when the best move is forcing, else `anything_here`. The end card question then stays true.
  - Order: newest game first, then the larger drop, then the lower ply.
- `slide_arm(user_id)`: SHA-256 of `g14/<user>`, slide or control.
- No new item kind. So no migration and no API schema change. The web player plays it as any own-game item.

## Planner and store
- `PlannerInput.slide`: one candidate item or None.
- `load_inputs` runs `slide_items` on the unfiltered recent moves, since the used filter would break runs.
  - Then it drops candidates whose move is used in 14 days or solved, like other moves. The first one left is the candidate.
- `compose` claims the slide item first among the own-game core slots. It counts toward `OWN_GAME_MAX`.
  - A position already in the session is never claimed twice.
- `today_session(..., slides=False)`: the build clears the candidate unless the flag is on and the arm is slide.
  - It logs `slide_item` with `day`, `arm`, `flag`, `shown`, `game_id` and `ply`. `shown` is true when the item sits in the plan.
  - The event sits in the build savepoint. A lost race removes it with the session.
- The router passes `settings.slide_items_enabled`. The prewarm worker passes it too.

## Metric
- `docs/product/growth-retention-and-monetization.md`: a G14 paragraph and a query.
- Exposure: the first flagged `slide_item` event per user. Outcome: 7-day return, as G13.
- Guard: completion of that day's daily session is not 3 or more points under control.

## Files
- New: `api/src/premove/sessions/slide_items.py`, `api/tests/test_slide_items.py`, this plan.
- Changed: `api/src/premove/sessions/types.py`, `compose.py`, `store.py`, `today.py`, `router.py`, `api/src/premove/settings.py`, `api/src/premove/push/cues.py`, `workers/src/premove_workers/tasks.py`, `.env.example`.
- Tests: `api/tests/test_session_compose.py`. `api/tests/test_sessions_today.py` for the event (DB test, CI runs it).
- Docs: `docs/product/growth-retention-and-monetization.md`, `docs/product/design-notes.md`, `docs/process/session-log.md`, `plans/phase-g-h-rows.md` (G6 row), `ARCHITECTURE.md` (sessions row).

## Done means
- `uv run pytest api/tests/test_slide_items.py api/tests/test_session_compose.py -q -p no:cacheprovider`: pass.
- `uv run ruff format --check` and `uv run ruff check` on touched files: clean.
- `uv run mypy` on touched API and worker files: clean.
- CI green, the DB tests included.

## Size
About 70 lines of rule code, 50 of wiring, 150 of tests, 40 of docs.

## Self-review (docs/process/review-checklist.md)
1. Scope: PR 4 of the c8 plan only. No cash-in link, coach fact or guest planner change. Pass.
2. Fixed decisions: stored engine evals pick the move. No LLM. The coach path is untouched. Pass.
3. Dependencies: none. One server setting. Pass.
4. License: own code. Pass.
5. Security: no new endpoint. Reads filter by the caller's user id. Pass.
6. Tests: slide selection tests come before the rule. Pass.
7. Done means: each check has a command and a target. Pass.
8. Size: under 400 changed lines. Pass.
9. No speculative code: no new kind, prompt or UI. Pass.
10. Plain language: one rule per bullet. Pass.
11. Docs: named above. Pass.

## Decisions for Shrish
- When to turn the flag on. Recommendation: after one week of `slide_item` events with the flag off, to see how many users have a candidate.
- Guest sessions skip slides. `guest-plan.ts` mirrors the old planner. Recommendation: keep it so until the G14 read.

## Risks
- The two futures step needs a game move. Only ghost-arm items (D11) carry one. So control-arm ghost users see no reveal.
- The worst slide move is often an inaccuracy or a good move. Users may find it hard. The graded score (c9 PR A) still rewards a near-best move.
- Lichess evals vary in depth. The hold check in `find_slides` limits noise.

## New dependencies, services or top-level folders
- None
