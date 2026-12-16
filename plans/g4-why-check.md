# G4 Why check before the answer

Row G4 (`plans/phase-g-h-rows.md`). Branch `feat/why-check`.

## Goal

Before the user plays, the coach asks "What does the best move do?" with three options. One is true. Two are false on this board. The pick shows a one-line answer, then the board takes moves. On or off is randomized per item. Both arms are logged on `attempts`.

Done means: attempts store the arm, and a Playwright spec plays both arms.

## What exists

- `web/lib/session/why.ts` builds a why check from the item search: four reasons (mate, promotes a pawn, wins material, stops a threat). The answer is the first reason the best line shows. Each wrong option is false in every MultiPV line and on the board. It needs a critical position. No LLM.
- `web/lib/session/player.ts` asks it after a correct solve on a critical position (D5). The answer is not saved and shows no feedback.
- The item player runs the item search on mount, then the board takes moves. Threat searches run on demand.
- Per-item arms: D3 (`punish.py`) and D11 hash the user and the item with SHA-256. Route code fills the arm, so cached entries get it.
- D20 stores its pick on `attempts.confidence` with a migration.

## Choices

1. Options are built in the browser. The engine runs only there, and the item search is already done. The API stores the arm and whether the pick was right.
2. Certified options. The true reason needs two keys:
   - The engine's best line shows it (the D5 rule).
   - The item's stored solution move equals the engine's best move. The stored move comes from the offline game analysis or the Lichess puzzle, a separate run. So the reason belongs to the move the user must find.
   - Mate also needs a rules check: chess.js replays the best line and reaches checkmate.
   - A stopped threat already needs two null-move searches: a threat before, none after the best line's first two plies.
3. Each false option is checked against the board:
   - It shows in no MultiPV line and not in the stored solution line.
   - Material: no opponent piece hangs (SEE). Promotes: no legal promotion. Stops a threat: no threat before. Mate: no legal move mates at once.
   - A fact the engine finds but cannot certify is neither the answer nor an option.
4. Item kinds: better move, conversion, anything here and puzzles, all roles. Not which-blunder: its question is already a pick, and it has no best move to explain. Not a D23 worked example: the coach plays it, and "I know this one" says the user knows the idea.
5. Arm: `why_arm(user, item)` is `on` or `off` from the first byte of SHA-256 of `g4/<user id>/<item id>`. Even means on. No trial window. Daily and card sessions. Guest sessions get no arm.
6. Both arms run the same searches before the board opens. So both wait the same time, and the off arm knows when a check could have been built. The pick is timed in the item clock, as the thinking it replaces.
7. Feedback after the pick: "Right. The best move wins material. Now find it." or "Not this one. The best move wins material. Now find it." The pick then works like a hint, but it does not count as one. The arm comparison carries that cost. Decision 1.
8. The off arm keeps today's screens, the D5 check after the solve included. The on arm skips the D5 check on an item it already asked.

## Order with other arms

- D23: a worked item has no why arm. After "I know this one" the item plays with no why check.
- D20: the How sure toggle shows in the move phase, so after the pick, with the board.
- D3: refutations come after wrong moves, so after the pick. No change.
- D21 and D17: post-answer cards. No change. The options name results (mate, material), never a card, so they do not give away the D21 name.
- D11 ghost: after the solve. No change.

## Rules (pure)

### API, `api/src/premove/sessions/why_check.py`

- `why_arm(user_id, item_id)`, as above.
- `with_why(session, user_id)`: a copy with the arm on each eligible item. Which-blunder and worked items keep None.
- `why_values(arm, sent, kind, worked)`: the `attempts` values. `sent` is the body's `why_check`: `right`, `wrong`, `unpicked` or None.
  - None, which-blunder, or a worked item: no arm, no result.
  - On arm with `right` or `wrong`: arm `on`, `why_right` true or false.
  - Off arm with `unpicked`: arm `off`, no result.
  - Any other pair is a client that does not match the arm: no arm, no result.

### Web, `web/lib/session/why.ts`

- `whyCheck` takes `target`, the stored solution move, and applies choices 2 and 3. The D5 check gets the same rules.

### Web, `web/lib/session/player.ts`

- After the item search, an item with `why_arm` goes to `reason-pending` at the start position, not `move`.
- `why-ready` with a check: the on arm shows `reason`, the off arm goes to `move` and keeps the check as unpicked. With no check: `move`, nothing kept.
- `answer` in `reason` keeps the pick and goes to `move`.
- `attemptResult` adds `why_check`: `right`, `wrong` or `unpicked` when a check was built.
- `solve` skips the D5 check when the pick was asked.

## Log

`attempts.why_arm` (`on`, `off`, NULL) and `attempts.why_right` (boolean, NULL). Checks `why_arm_known` and `why_right_on_arm`: `why_right` is set exactly when the arm is on. NULL arm means no check was built or the item has no arm. No event: there is no trial window to read, and the attempt row already holds the session, item and time. Both arms carry the same eligibility, so solve rates compare like for like.

## API

- `sessions/why_check.py`, pure, as above.
- `sessions/schemas.py`: `WhyArm`, `WhySent`, `TodayItem.why_arm`, `AttemptBody.why_check`.
- `sessions/router.py`: `GET /sessions/today` and `POST /sessions/card` apply `with_why`. No new route.
- `sessions/progress.py`: `save_attempt` reads the item kind when `why_check` is set and stores `why_values`.
- `db/models.py` and a migration: the two columns and checks.
- Regenerate `packages/api-client`.

## Web

- `web/lib/session/why.ts`: the target key, the mate replay, the static mate and solution checks.
- `web/lib/session/player.ts`: as above.
- `web/app/session/item-player.tsx`: the `reason-pending` effect reuses the D5 searches. The `reason` group "What does the best move do?" with three buttons, and the feedback line in the status region. Native buttons. Nothing animates.

## Tests first

- `api/tests/test_session_why_check.py` (pure): the arm is stable, near half over 200 items, differs from D3 on some items. `with_why` skips which-blunder and worked items. `why_values` for every arm and pick pair.
- `api/tests/test_session_why_routes.py` (DB, CI): the today answer carries the arm, an on-arm attempt stores the arm and the result, an off-arm attempt stores the arm only, a mismatched pick stores nothing, a which-blunder item stores nothing. The migration round trip and the check constraints.
- `web/lib/session/why.test.ts`: no check when the stored move differs from the best move, no mate answer without a replayed mate, no mate distractor when a move mates at once, no distractor the solution line shows.
- `web/lib/session/player.test.ts`: on arm goes to `reason`, the pick leads to `move`, the result carries `right` or `wrong`. Off arm goes to `move` with `unpicked`. No check means no field. The D5 check is skipped after a pick.
- `web/app/session/item-player.test.tsx`: the on arm shows the group, a pick shows the line and opens the board.
- `web/e2e/why-check.spec.ts` (CI): one item per arm with the real engine. The on arm picks, sees the line, plays, and sends `right` or `wrong`. The off arm plays at once and sends `unpicked`.

## Security

No new route. The two routes keep `CurrentUser`. The server recomputes the arm from the user and the item, so a client cannot choose its arm. A forged result only changes the user's own rows.

## Dependencies

None.

## Size

Planned: about 90 API lines, 35 migration lines and 150 web lines. Tests and generated files extra. One PR: the API alone would store arms no user sees.

## Checks

- `uv run ruff format --check api`, `uv run ruff check api`, `uv run mypy` on the CI paths.
- `uv run pytest -q --tb=short -p no:cacheprovider api/tests/test_session_why_check.py`. DB tests, the migration round trip and Playwright run in CI. Docker stays off.
- `uv run python -m premove.openapi_export packages/api-client/openapi.json`, `npm run generate -w @premove/api-client`.
- In `web/`: `npm run typecheck`, `npm run lint`, `npm run format:check`, vitest on the touched tests with one worker.

## Docs

- `docs/reference/schema-v1.md`: the two columns.
- `ARCHITECTURE.md`: the sessions row and the web session rows.
- `docs/product/growth-retention-and-monetization.md`: one query, solve rate per arm.
- `docs/product/design-notes.md`, `docs/process/session-log.md`: one dated line each.
- `plans/phase-g-h-rows.md`: the G4 row only.

## Self-review (docs/process/review-checklist.md, plan review)

1. Scope: pass. Only G4. The coach text, relations and G2e probes stay out.
2. Fixed decisions: pass. The engine builds every option in the browser. No LLM. Reduced motion needs nothing.
3. Dependencies: pass. None.
4. License: pass. No GPL code.
5. Security: pass. No new route. Both routes check auth. The server sets the arm.
6. Tests: pass. Named above. The arm, the option rules and the stored values come first.
7. Done means: pass. The columns land on `attempts`. The Playwright spec plays both arms in CI.
8. Size: pass. About 275 code lines.
9. No speculative code: pass. One arm, one pure value rule, two phases.
10. Plain language: pass. Decisions below.
11. Docs: pass. Listed above.

## Decisions for Shrish

1. Feedback after the pick. (a) Show the true reason at once, built: feedback while the board is in front of the user. (b) Hold it until after the solve: the pick stays a pure guess, but a wrong pick gets no help. Recommendation: (a). Read the solve rate per arm after two weeks.
2. The G2e reasons (relations, refutations, prevention) need the coach probes and the API oracle. (a) Keep the four D5 reasons with the new keys, built. (b) Add relation reasons once the coach probes run in sessions. Recommendation: (a) now, (b) as its own row.
3. Time. (a) The pick is timed, built, so `time_ms` holds the thinking in both arms. (b) Untimed, as the D5 check. Recommendation: (a).

## Status

Built 2026-12-16 on `feat/why-check`. Self-reviewed against the plan checklist above. Local checks pass: ruff format and check, mypy on the CI config, the 16 pure G4 tests and the D3 tests. Web typecheck, lint, format and vitest on `lib/session` and `app/session` with one worker. DB tests (`test_session_why_routes`), the migration round trip and the Playwright spec run in CI. The API client is regenerated. Docker stayed off.

Built size: about 310 code lines (API 107, migration 43, web 160), docstrings included. Tests, docs and generated files extra.

Changes from the plan: the "Analyzing the position" line also shows while the check builds. A Vitest case pins the Playwright position, so the spec's check holds mate and two false options.
