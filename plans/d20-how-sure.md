# D20 How sure?

Design queue row D20 (`plans/design-queue.md`, evidence section #sure in the "Premove design loop" artifact). Branch `feat/how-sure`.

## Goal

In the sure arm, the user says how sure they are of a move: "Play, sure" or "Play, guessing". A sure miss gets the coach question first and returns about a week later. A guessed right answer returns sooner. One calibration line shows after 20 answers: "When you were sure, you were right 8 of 10 times." Each user gets one arm for 21 days, sure or plain. Both arms are logged.

## What exists

- The board has no move button. A tap on a piece, then a tap on its target, plays the move at once. No confirm step. A promotion opens a picker.
- `attempts` stores `correct`, `hints_used`, `time_ms` and `skipped`. No confidence.
- `returns.due_returns` brings back an item whose newest attempt reached hint step 3, 3 days later. One return item per session, role `core`, kind `review`.
- The hint ladder (D6) starts with the coach question: `hint1`, from the threat search and engine facts. No LLM.
- D13 and D18 keep a per-user arm over a fixed window from the first exposure. D18 logs its arm in `events` with no migration.
- There is no You page. The signed-in home shows the week journey and its growth line.

## Choice: the move action without an extra tap

The row asks for two buttons. A confirm step with two buttons adds one tap to every move. Instead, a two-button toggle sits under the board: "Play, sure" and "Play, guessing". "Play, sure" starts pressed. The user taps "Play, guessing" only when guessing, then plays the move on the board as now. So the common path keeps two taps per move.

Trade-off: an untouched toggle logs "sure". That reads "did not flag a guess", not a stated certainty. The calibration line still means what it says for a user who flags guesses. The metric reads both labels as stated.

## Rules

### Arm

- `how_sure_arm(user_id)`: `sure` or `plain`, from the first byte of SHA-256 of `d20/<user id>`. Even means sure.
- `TRIAL_DAYS = 21`. `in_trial(first, day)`: true with no `how_sure` event yet, or `day` under 21 days after the first one. After the trial nobody sees the toggle (as D13 and D18).
- Daily sessions only. Card and guest sessions get no arm.
- `GET /sessions/today` adds `how_sure: "sure" | "plain" | null`. Null outside the trial and for an empty session.

### Confidence

- `attempts.confidence`: `sure`, `guess` or NULL. Check `confidence_known`. A migration, so the return rule can read it with the attempt.
- The toggle shows in the sure arm before the first try of an item: in the move and choose phases, at the start position, with no wrong try. It resets to "Play, sure" for each item. The first try fixes it.
- Which-blunder picks get no toggle. A review of one would ask for the blunder.
- `AttemptBody.confidence` is optional. The server stores it only in the sure arm inside the trial. Otherwise it stores NULL.

### Sure miss

- The first wrong try made as "sure" raises the hint ladder to step 1. After the refutation, the coach question shows before the user tries again. The D3 refutation still comes first, so the D3 trial stays intact.

### Returns

- `return_after(attempt)`: days to wait, or None.
  - Skipped: None.
  - Sure and not correct: 7 days.
  - Guess and correct: 2 days. "Sooner" than the week, and sooner than the D6 step-3 return.
  - Hint step 3: 3 days, as before.
- `due_returns` sorts by due day, then attempt time, then item id. One return item per session still.
- A new attempt on the item ends the return. A new sure miss starts it again.

### Calibration line

- `GET /sessions/calibration`: `{answers, sure, sure_right}` over the user's unskipped attempts with a confidence. `CurrentUser`, owner-filtered.
- Web `calibrationLine(c)`: null under 20 answers or with no sure answer. Else "When you were sure, you were right X of Y times." ("1 time" for one).
- Shown on the signed-in home under the week journey. Nothing on load or error.

### Log (event `how_sure`, no new table)

- One event per new attempt in a daily session inside the trial, both arms, in the attempt's transaction.
- Props: `session_id`, `item_id`, `day`, `arm`, `confidence` (null in the plain arm). No personal data.

## API

- `api/src/premove/sessions/how_sure.py`, pure: `EVENT`, `TRIAL_DAYS`, `how_sure_arm`, `in_trial`, `how_sure_props`.
- `returns.py`: `LastAttempt.correct` and `.confidence`, `return_after`, the new sort.
- `schemas.py`: `Confidence`, `HowSureArm`, `AttemptBody.confidence`, `TodaySession.how_sure`, `Calibration`.
- `store.py`: `_return_attempts` reads step-3 and confident attempts. `first_how_sure_day`, `calibration`.
- `progress.py`: `save_attempt` stores the confidence and logs the event.
- `router.py`: `get_today` sets `how_sure`. New `GET /sessions/calibration`.
- `db/models.py` and a migration: `attempts.confidence`.
- OpenAPI changes, so regenerate `packages/api-client`.

## Web

- `web/lib/session/player.ts`: `confidence` in the state, action `confidence`, `canSetConfidence`. A sure first miss raises step 1. `attemptResult` adds `confidence` when set.
- `web/app/session/item-player.tsx`: the toggle under the board, `role="group"`, two buttons with `aria-pressed`. Static, no motion. Prop `howSure`.
- `web/app/session/session-run.tsx`, `session-client.tsx`: pass `how_sure === "sure"` through.
- `web/lib/session/calibration.ts`: `getCalibration`, `calibrationLine`.
- `web/app/calibration-line.tsx`: the line on home. `web/app/page.tsx` mounts it.

## Metric queries (growth doc)

1. Re-test accuracy: per arm, misses in the trial (not correct, not skipped) and their next attempt on the same item. Sure arm: sure misses only. Plain arm: all misses. Target: sure arm 5 or more points higher.
2. Session time: mean summed `time_ms` per completed daily session in the trial, per arm. Target: the sure arm under 20 s higher.

## Tests first

- `api/tests/test_session_how_sure.py` (pure): the arm is stable, both arms near half over 200 ids, differs from the D18 arm on some ids, trial edges at 20 and 21 days, props.
- `api/tests/test_session_returns.py` (pure): a sure miss returns at 7 days and not at 6, a guessed solve at 2 and not at 1, a sure solve and a guessed miss never, a skip never, the sort by due day.
- `api/tests/test_session_how_sure_routes.py` (DB, CI): the today answer carries the arm, a sure-arm attempt stores its confidence and one event, a plain-arm attempt stores NULL, no event after 21 days, a card session logs nothing, the calibration counts, another user's attempts do not count.
- `api/tests/test_authz.py`, `api/tests/test_no_lichess.py`: the new route.
- `web/lib/session/calibration.test.ts`: the line under and at 20, no sure answers, one time. `getCalibration` failures.
- `web/lib/session/player.test.ts`: confidence default, the toggle closes after the first try, a sure first miss raises step 1, a guess miss does not, the result carries the confidence.
- `web/app/session/item-player.test.tsx`: the toggle shows in the sure arm only, `aria-pressed` follows the press, the body carries `guess`.

## Security

One new route with `CurrentUser`, owner-filtered. The new column sits on `attempts`, which deletion and export already cover. Event props hold ids, a day and fixed labels.

## Dependencies

None.

## Size

Planned: about 150 API lines, 25 migration lines and 130 web lines. Tests extra. One PR.

Built: about 200 API lines, 34 migration lines and 140 web lines added, 38 removed. About 410 in all, docstrings included. Kept as one PR: the API alone would log an arm no user sees.

## Checks

- `uv run ruff format --check api`, `uv run ruff check api`, `uv run mypy` on the CI paths.
- `uv run pytest -q --tb=short -p no:cacheprovider api/tests/test_session_how_sure.py api/tests/test_session_returns.py`. DB tests and the migration round trip run in CI. Docker stays off.
- `uv run python -m premove.openapi_export packages/api-client/openapi.json`, `npm run generate -w @premove/api-client`.
- In `web/`: `npm run typecheck`, `npm run lint`, `npm run format:check`, vitest on the touched tests.

## Docs

- `docs/product/growth-retention-and-monetization.md`: the D20 queries.
- `docs/reference/schema-v1.md`: the `confidence` row.
- `ARCHITECTURE.md`: the sessions row.
- `docs/product/design-notes.md`, `docs/process/session-log.md`: one dated line each.
- `plans/design-queue.md`: the D20 row only.

## Self-review (docs/process/review-checklist.md, plan review)

1. Scope: pass. Only D20. The D17 rule prompt and the post-answer area stay out.
2. Fixed decisions: pass. The coach question is the D6 engine-fact template. No LLM. FastAPI, Postgres, Next.js. Reduced motion: the toggle has no motion.
3. Dependencies: pass. None.
4. License: pass. No GPL code.
5. Security: pass. One new route with `CurrentUser`. No client database access.
6. Tests: pass. Named above. Pure tests for the arm and returns come first, then the line.
7. Done means: pass. Confidence lands in `attempts`. Both arms land in `events` as `how_sure`. The growth doc queries read them.
8. Size: pass. About 300 code lines.
9. No speculative code: pass. One arm function, one return rule.
10. Plain language: pass. Choices and decisions listed.
11. Docs: pass. Listed above.

## Decisions for Shrish

1. Toggle or confirm step? (a) A toggle preset to "Play, sure", built: no extra tap, but an untouched toggle logs "sure". (b) Two buttons after each move: honest labels, one extra tap per move. Recommendation: (a), and read the guess share. Under 5% guesses suggests users ignore it.
2. Where does the calibration line live? No You page exists. (a) Home under the week journey, built. (b) The account page. (c) A You page as its own row. Recommendation: (a) until a You page exists.
3. The plain arm has no scheduled return for misses. Its re-tests come later and fewer. (a) Compare as built and read the delay. (b) Give plain-arm misses the same 7-day return, so only the label and the coach question differ. Recommendation: (b) if the first read shows too few plain re-tests.

## Status

Built on `feat/how-sure`. Local checks pass: ruff format and check, mypy on the CI config, the pure how-sure, returns, compose, ghost and punish tests. Web typecheck, lint, format and vitest on `lib/session`, `app/session`, the home page and the calibration line. DB tests (how-sure routes, store, schema, today, authz, no-Lichess) and the migration round trip run in CI. The API client is regenerated. Docker stayed off. No screenshots: no local dev server.
