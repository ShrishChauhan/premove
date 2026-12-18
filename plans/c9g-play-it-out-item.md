# Plan: the play-it-out session step (c9 shape E, row G16)

- Status: PR 1 and PR 2 merged 2026-12-18. PR 3 built 2026-12-18. Self-reviewed. Build thread, no Cowork step.
- Source: "Next step" in `plans/c9f-play-it-out.md`. The round 2 gate passed at 14.6 points.
- Follows `plans/c8c-slide-items.md` (the slide item, arm G14) and `plans/c9e-slide-mix.md`.
- Out of bounds: the coach path (`premove_chess.coach_*`, `coach_eval.py`, `coach_claims.py`, the coach endpoint).

## Task
- After a slide item in a daily session, offer a play-it-out step.
- From the slide start, the user plays up to 8 of their own moves. Maia-2 answers at the user's rating plus 200, always its top move.
- Stockfish in the browser scores the start and the end at depth 12.
- The best line from the start gives a reference end. Its end position gets one more depth 12 search.
- End text gives both numbers and names no concept: "You kept 41% win chance. Best play keeps 63%."
- Behind `NEXT_PUBLIC_PLAY_IT_OUT_ENABLED` (build-time, default false) and the G12 device gate. Desktop first. Phones wait for H3 part 3.
- Arm from SHA-256 of `g16/<user>/<item>`: play or control. One `play_it_out` event per new attempt of a slide item, in both arms.

## Split
- About 1,100 changed lines in all. Three PRs, never stacked. Each branches from main after the one before merges.
- PR 1 (this branch, `feat/play-it-out-item`): the API marker, arm, rating and event. The metric query. About 390 lines with tests.
- PR 2 (`feat/play-it-out-rules`): the web pure module and its tests. About 360 lines. Built locally, cherry-picked onto main after PR 1.
- PR 3 (`feat/play-it-out-step`): the step component, the player phase, the item player wiring and the flag.
- First plan: two PRs of 470 and 330 lines. The built PR 1 came to 750 lines, so the web module moved out.

## PR 1: API
- The slide item is a plain own-game item. Nothing marks it today. The build's `slide_item` event already names its game and ply.
- `today_session` marks it: one query joins the session's items to that day's shown `slide_item` events by game and ply.
  - It runs on builds and saved-row reads, not on cache hits. The cache keeps the mark.
- `TodayItem.play_out: PlayOut | None = None`. `PlayOut` holds `arm` (play or control) and `elo` (int or None).
  - Optional and nullable, so the generated TypeScript field stays optional. No web fixture changes.
  - `today_session` sets the arm. The route sets `elo` to the user's rounded rating, as G12 does.
- New pure module `api/src/premove/sessions/play_it_out.py`: `EVENT`, `play_arm`, `mark_slides`, `needs_rating`, `with_rating`, `play_props`.
- `AttemptBody.play_it_out: PlayItOutSent | None = None`. The browser sends it on every attempt of an item with `play_out`.
  - `outcome`: `off`, `no-model`, `gate`, `no-rating`, `skipped`, `control`, `declined`, `failed` or `done`.
  - `moves`: user moves played, 0 to 8. `start_win`, `end_win`, `best_win`: the user's win chance, 0 to 100.
  - A validator: the three win chances are set exactly when the outcome is `done`.
- `save_attempt` logs one `play_it_out` event per new attempt with a `play_it_out` body, on an own-game item. The arm is the server's.
- No migration. The event goes into `events`.
- Regenerate the API client.

## PR 2: web pure module (tests first)
- `web/lib/session/play-out.ts`:
  - `PLAY_OUT_MOVES = 8`, `PARTNER_GAP = 200`.
  - `startPlayOut(fen)`: the user plays the side to move.
  - `playMove(state, uci)`: plays a legal move for the side to move. It counts user moves. It refuses once the play-out is over.
  - `playOutOver(state)`: the game ended, or the partner answered the user's 8th move.
  - `partnerMove(odds)`: Maia-2's top move, ties by UCI, through `topMoves` from G12.
  - `endWin(fen, user, lines)`: the user's win chance. Mate scores 0 or 100, a draw 50. Else the first line's eval.
  - `referenceFen(fen, best)`: the best line from the start, up to 16 plies.
  - `playOutBlock(input)`: why the step is not offered, in check order: off, no-model, gate, no-rating, skipped, control. Undefined means offer it.
  - `playOutText(end, best)`: the end text, rounded percentages.
- `web/lib/session/play-out.test.ts`: the move loop (turns, the user count, the 16-ply stop, mate stops early, illegal moves), the partner pick and its tie rule, the scores for both colours, mate and draw ends, the reference line cap, the block order and the end text.

## PR 3: the step
- `web/app/session/play-out.tsx`: an offer card with "Play it out" and "Not now", then the board, then the end text with "Continue". It reuses `Board` and the two-futures button pattern.
  - Maia-2 runs through the shared client from `human-hint.ts`. The partner plays `eloSelf = elo + 200`, `eloOppo = elo`.
  - Searches: `searchDeep(start, 1)`, `searchDeep(end, 1)` and `searchDeep(referenceFen, 1)`. The engine queue runs them one at a time.
  - A failed Maia-2 call or search ends the step with outcome `failed`.
  - The board swaps with no animation. Reduced motion needs nothing more.
- `web/lib/session/player.ts`: a `play-out` phase after an answered slide item, after the ghost and the two futures. The attempt carries `play_it_out`.
- `web/app/session/item-player.tsx`: renders the step. The clock does not run in it.
- `.env.example`: `NEXT_PUBLIC_PLAY_IT_OUT_ENABLED=false`.
- Tests: `play-out.test.tsx` (offer, decline, a full loop with fakes, the end text, a failure), `player.test.ts` (the phase only on slide items with the flag, the body field in each case).
- Size: about 330 lines with tests.

### Built (PR 3, 2026-12-18)
- `web/app/session/play-out.tsx`: `PlayOutStep`. Offer card, then the board, then the end text and "Continue".
  - The start search runs on accept, beside the game. It gives the start score and the best line.
  - The reference end and the game end get one depth 12 search each. A finished game needs no search.
  - The status line reads "Your move, n of 8.", "Your partner is thinking" or "Scoring the game".
  - The offer names the gap: a partner 200 points above the user's rating.
- `web/lib/session/human-hint.ts`: `sharedMaia()` exports the one page client. The hint uses it too.
- `web/lib/session/player.ts`: `initPlayer` takes a block function. It reads both cases once, answered and skipped.
  - The `play-out` phase follows the two futures, or the answer when no futures show.
  - `played-out` stores the step's report. `attemptResult` sends it, else the block outcome with 0 moves.
- `web/app/session/item-player.tsx`: reads the flag, the Maia-2 config and the device gate. Renders the step. The clock stays stopped.
- `.env.example`: `NEXT_PUBLIC_PLAY_IT_OUT_ENABLED=false`.
- Tests: `play-out.test.tsx` (offer and decline, a partner reply at 1700 against 1500, a mate end, a Maia-2 failure). `player.test.ts` (the phase, its order after futures, each block outcome). `item-player.test.tsx` (the flag off sends `off`).
- No Playwright spec. The two-futures step has none either.
- Size: 428 changed lines, 157 of them tests.

### Self-review (PR 3, docs/process/review-checklist.md)
1. Scope: the step, the phase and the flag. No coach change, no API change. Pass.
2. Fixed decisions: Stockfish WASM scores. Maia-2 runs in the browser and only plays. No LLM. Pass.
3. Dependencies: none new. Pass.
4. License: own code. The Board is the project's own. Pass.
5. Security: no new endpoint. The attempt goes through the existing authed route. Pass.
6. Tests: named above. The pure rules were tested first in PR 2. Pass.
7. Done means: vitest on the session folders, eslint, prettier and tsc pass locally. CI runs the build and Playwright. Pass.
8. Size: 428 lines with tests, about the 400 line bar. Pass.
9. No speculative code: every field serves G16. Pass.
10. Plain language: the end text names no concept, only two win chances. Pass.
11. Docs: this plan, design notes and the session log. Pass.
12. Reduced motion: the board swaps with no animation. Pass.

## Metric (G16)
- `docs/product/growth-retention-and-monetization.md`: a G16 paragraph and a query.
- Exposure: the first eligible event per user and item. Eligible outcomes: `control`, `declined`, `failed`, `done`.
- Outcomes: 7-day return, as G14. In the play arm, the done share and the mean of `end_win - best_win`.
- Guard: same-day completion in the play arm is not 3 or more points under control.
- Read it only after H3 part 3 lets devices pass the gate.

## Files (PR 1)
- New: `api/src/premove/sessions/play_it_out.py`, `api/tests/test_play_it_out.py`, this plan.
- Changed: `api/src/premove/sessions/schemas.py`, `today.py`, `router.py`, `progress.py`.
- DB tests (CI runs them): `api/tests/test_sessions_today.py` (the mark), `api/tests/test_session_progress.py` (the event, the rating).
- Generated: `packages/api-client/openapi.json`, `packages/api-client/src/schema.d.ts`.
- Docs: `docs/product/growth-retention-and-monetization.md`, `docs/product/design-notes.md`, `docs/process/session-log.md`.

## Done means (PR 1)
- `uv run pytest api/tests/test_play_it_out.py -q -p no:cacheprovider`: pass.
- `uv run ruff format --check` and `uv run ruff check` on touched files: clean. `uv run mypy` on touched API files: clean.
- `git diff --exit-code -- packages/api-client` after regenerating: clean.
- PR 2, in `web`: `npx vitest run lib/session/play-out.test.ts`, `npx eslint` and `npx prettier --check` on its files, `npm run typecheck`: pass.
- CI green, the DB tests included.

## Size (PR 1)
- Planned: API about 110 lines, tests about 120.
- Built: API 166 changed lines with the DB tests, the module 66, its tests 156. About 390 in all, plus the generated client.

## Self-review (docs/process/review-checklist.md)
1. Scope: the G16 step only. PR 1 builds the data path. No coach change, no phone path. Pass.
2. Fixed decisions: Stockfish WASM scores. Maia-2 runs in the browser and only plays. No LLM. Pass.
3. Dependencies: none new. Pass.
4. License: own code. Maia-2 MIT. Stockfish stays in its worker. Pass.
5. Security: no new endpoint. The attempt route checks auth and the session owner. The event holds no personal data. Pass.
6. Tests: named above. Pure chess tests come first. Pass.
7. Done means: each check has a command and a target. Pass.
8. Size: PR 1 about 390 lines with tests. PR 2 about 360. PR 3 about 330. Pass.
9. No speculative code: the PR 1 fields serve PR 2 and PR 3, both planned here in full. Pass.
10. Plain language: one rule per line. Pass.
11. Docs: named above. Pass.

## Decisions for Shrish
- The partner rating base. Option A: the user's current rating (G8), as G12 uses. Option B: the band floor, as the gate did. Recommendation: A. Maia-2 bins ratings by 100 anyway.
- The step is opt-in ("Play it out" or "Not now"). Option: start it at once. Recommendation: opt-in, since it adds up to 2 minutes to a 10-minute session.
- Nothing shows until H3 part 3 writes the device gate. Recommendation: keep it so. No phone or laptop passes today.

## Risks
- Tactics decide many playouts, as in the gate. The end text reports the numbers only.
- Three depth 12 searches and up to 8 Maia-2 calls take time on a slow laptop. The step shows a status while it waits.
- A depth 12 start eval can miss a deep idea. The reference end uses its own search for that reason.

## New dependencies, services or top-level folders
- None
