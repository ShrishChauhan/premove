# Plan: G12, human-optimal hint

- Status: paused 2026-12-17 (Shrish paused all building). WIP commit on `feat/human-advice`, no PR.
  - Done: API arm, rating, body field, event and tests. Client regenerated. Web `human-hint.ts`, player, hints and item player, with tests.
  - Passing: `test_human_hint.py` (pure), ruff and mypy on touched API files. Vitest on `human-hint`, `player` and `hints` (109 tests).
  - Left: DB tests in CI, web typecheck and lint against the worktree client, `app/session` vitest, the growth doc query, design-notes and session-log lines, the G12 row result, the PR.
  - Known: local typecheck read the main checkout's api-client through the node_modules junction, so it saw the old schema. Recheck on resume.
- Row: G12 in `plans/phase-g-h-rows.md`. Deps: H3 (parts 1 and 2 merged), H4 (G12 go).
- Branch: `feat/human-advice` from main.

## Goal
- On own-game items, the hint can point at a move a player of the user's rating would find. Maia-2 proposes it. Stockfish confirms it.
- The hint type is randomized per item: `human` or `engine`. Both arms are logged.
- The human hint runs only on devices that pass the H3 gates. Phone gates are unmeasured, so no device passes today.
- Done means: the fallback works with Maia-2 off, and the kill switch flag is tested.
- Design is on hold. The hint reuses the existing hint ladder and card. No new screen.

## What exists
- `web/lib/maia/client.ts` (H3 part 2): `createMaia()` and `maiaConfig()`. `NEXT_PUBLIC_MAIA_ENABLED` is the kill switch, default off. `NEXT_PUBLIC_MAIA_MODEL_URL` is empty by default. `predict` answers `ok` with move odds, or `unavailable` with `off`, `no-model` or `failed`.
- The hint ladder in `web/lib/session/player.ts` and `hints.ts`: step 1 a question, step 2 the marked piece, step 3 the move and the engine line. All three point at `target`, the item's solution.
- Own-game judge: the solution, or any move that loses under `INACCURACY_DROP` (5) win-chance points against the item search. The after-move search is `engine.searchAfter`, memoized per position and move.
- A hinted attempt is never correct. The API rejects a correct attempt with a hint. G8 counts it as a miss. This stays.
- Per-item arms: D3 `punish_arm` and G4 `why_arm`, SHA-256 of `<row>/<user>/<item>`, set by the today route.
- The user's rating: `user_rating(game ratings, elo_offset)` in the API (G8). The browser does not know it.

## The choice rule (H4 card, exact)
1. Maia-2 at the user's rating for both sides, as H4 did for puzzles. The API rounds the G8 rating to an integer. The encoder maps it to a Maia bin.
2. Take Maia's top k = 3 moves: probability high to low, ties by UCI text, as H4's `top_moves`.
3. Score each with `engine.searchAfter` (the same memoized search the judge uses). Scores are centipawns from the mover's view, mate as 100,000. No reply and mate is a mate. No reply and stalemate is 0.
4. Best score: the item search's best line, or a candidate that scores higher (H4: a restricted search that beats the full one becomes the best).
5. A candidate is confirmed when its score is 50 cp or less below the best. 50 is kept, 51 drops.
6. Guard: a confirmed move must also pass the own-game judge (drop under 5 points). Inside 1,000 cp a 50 cp gap is at most about 4.6 points, so this never drops a move today. It keeps a named move from ever being judged wrong.
7. Pick: the first confirmed move in Maia order that differs from the engine best (H4 decision: prefer a different move when one exists). Else the engine best, when confirmed. Else none.

## The gate (H3 part 3 fills it)
- `deviceGate()` reads `localStorage["premove-maia-gate"]`: `{ v: 1, p95Ms, memMb }`, an on-device benchmark result.
- It passes only when `v` is 1, `p95Ms` is under 150 and `memMb` under 600. These are the budget phone gates: H3 part 2 latency, and the 600 MB worker memory Shrish approved on Dec 17.
- Nothing writes the key in this PR. H3 part 3 writes it after a benchmark on the device. Default: not passed.
- The gate runs before Maia-2 starts, so a failing device downloads nothing.

## Fallbacks, in check order
The engine hint shows unchanged in each case. The reason is logged.
1. `off`: `NEXT_PUBLIC_MAIA_ENABLED` is not `true` (the kill switch).
2. `no-model`: no model URL.
3. `gate`: the device gate fails.
4. `no-rating`: the item carries no rating.
5. `slow`: no answer within 3 s, or no answer yet at the first hint step.
6. `failed`: Maia-2 answers unavailable, or a search throws.
7. `none`: no top-3 move is confirmed.

## Arm and hint type
- `hint_arm(user, item)`: first byte of SHA-256 of `g12/<user id>/<item id>`. Even is `human`, odd is `engine`.
- The today route sets `hint_arm` on own-game items (source `user_game`, not which-blunder). Cached entries get it too, as with D3.
- In the human arm it also sets `hint_elo`, the rounded G8 rating. One extra rating read, only when a human-arm item exists.
- The browser freezes the hint type when the first hint step appears (a press, a close-item miss or a D20 sure miss). Human only when the confirmed move is ready then. The whole ladder then points at that move. A change mid-ladder would confuse.
- Puzzles, which-blunder picks, card and guest sessions get no arm. They play as before.

## Hint copy (human source)
- Step 1: the same question rule, run on the human move.
- Step 2: the human move's piece is marked, with the same text.
- Step 3: "Players near your rating find Nf3. It stays within half a pawn of the best move." Both squares of the move are marked.
- Plain template text. No LLM.

## Logging (no migration)
- `AttemptBody.human_hint`: `{ source, fallback }`. The browser sends it on own-game items with an arm. `source` is `human`, `engine`, or null with no hint. `fallback` is set only when the human arm fell back.
- Validation: null source exactly when `hints_used` is 0. A human source has no fallback. A fallback comes with the engine source.
- Event `human_hint`, one per new attempt on an own-game item that sent the field. Props: `session_id`, `item_id`, `arm` (the server's), `source`, `fallback`, `hints_used`, `skipped`. Both arms log.
- The attempt row stays as it is. Event only, as with D3.

## Metric (growth doc)
- Per arm, over the first hinted attempt per user and item: the share finished without a skip, and the re-test correct share 3 or more days later (the D3 window).
- Exposure: the human source share in the human arm.
- Guard: the human arm's finish share is not 3 or more points under the engine arm.
- Read only after H3 part 3 lets devices pass the gate.

## Files
API:
- `api/src/premove/sessions/human_hint.py` (new, pure): `hint_arm`, `with_hint`, `hint_props`, `EVENT`.
- `api/src/premove/sessions/schemas.py`: `HintArm`, `HintFallback`, `HumanHintSent`, `TodayItem.hint_arm` and `hint_elo`, `AttemptBody.human_hint` and its checks.
- `api/src/premove/sessions/store.py`: public `current_rating(conn, user_id)`.
- `api/src/premove/sessions/router.py`: the daily route sets arms and the rating.
- `api/src/premove/sessions/progress.py`: logs the event. `human_hint` joins `_LOGGED_ONLY`.
- `packages/api-client`: regenerated.

Web:
- `web/lib/session/human-hint.ts` (new): `moverCp`, `topMoves`, `chooseHumanMove`, `deviceGate`, `findHumanHint`.
- `web/lib/session/player.ts`: the `human-hint` action, the frozen source, the pointer move, `human_hint` in the result.
- `web/lib/session/hints.ts`: `humanHint3`.
- `web/app/session/item-player.tsx`: one effect asks for the human hint in the human arm.

## Tests first
- `web/lib/session/human-hint.test.ts`:
  - `moverCp`: White and Black views, mate as 100,000 with its sign.
  - `topMoves`: k = 3, ties by UCI.
  - `chooseHumanMove`: 50 cp kept, 51 dropped. A different move beats the engine best. The best alone when no other move is confirmed. A candidate above the item best becomes the best. Moves outside the top 3 never count. None when nothing is confirmed.
  - `deviceGate`: no key, bad JSON, wrong version, slow and heavy results fail. A passing result passes.
  - `findHumanHint`: each fallback in order. The kill switch never starts Maia-2 and never searches. The gate fails before Maia-2 starts. A slow Maia-2 gives `slow`. A throw gives `failed`. A happy path gives the move.
- `web/lib/session/player.test.ts`: the human arm freezes the human move at the first hint and points steps 2 and 3 at it. A late answer keeps the engine hint with `slow`. The engine arm and items with no arm play as before. `human_hint` in the result.
- `web/lib/session/hints.test.ts`: the step 3 copy.
- `api/tests/test_human_hint.py` (pure): arm stable and near half over 200 ids, apart from the G4 arm on some ids. `with_hint` sets own-game items only and the rating only with a human item. Props. Body checks reject a human source with a fallback and a null source with hints.
- `api/tests/test_session_progress.py` (DB, CI): an own-game attempt with `human_hint` logs one event with the server arm.

## Security
- No new route. The today and attempt routes keep `CurrentUser`. Event props hold ids, counts and labels only. The localStorage gate is the user's own device data. It can only turn on a hint the engine still confirms.

## Dependencies
None.

## Size
About 120 API lines and 220 web lines. Tests and the generated client extra. One PR.

## Checks
- In `web/`: `npm run typecheck`, `npm run lint`, `npm run format:check`, vitest on `lib/session`, `lib/maia` and `app/session` with `--pool=threads --maxWorkers=1`. Expect pass.
- `uv run ruff format --check api`, `uv run ruff check api`, `uv run mypy` on the CI paths, `uv run pytest -q --tb=short -p no:cacheprovider api/tests/test_human_hint.py`. Expect pass. DB tests run in CI.

## What a user sees today
- Nothing changes. The kill switch is off by default and no device passes the gate. Every hint is the engine hint. Only the `human_hint` event is new.

## Docs
- `docs/product/growth-retention-and-monetization.md`: the G12 query.
- `docs/product/design-notes.md`, `docs/process/session-log.md`: one dated line each.
- `plans/phase-g-h-rows.md`: the G12 row only.

## Self-review (docs/process/review-checklist.md)
1. Scope: G12 only. The gate's writer and phone runs stay in H3 part 3. Pass.
2. Fixed decisions: Maia-2 and Stockfish in the browser. The engine confirms every named move. No LLM. Pass.
3. Dependencies: none. Pass.
4. License: no copied code. Stockfish stays in its worker. Pass.
5. Security: no new route. Both routes check auth. No secrets. Pass.
6. Tests: named above. Choice rule tests come first. Pass.
7. Done means: the checks list commands and results. Kill switch and fallback tests named. Pass.
8. Size: about 340 code lines. Pass.
9. No speculative code: the gate reader serves the row's device rule. It has no writer yet by design. Pass.
10. Plain language. Pass. 11. Docs step listed. Pass.
