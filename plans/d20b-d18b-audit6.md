# D20b No default confidence, D18b End rating

Design queue rows D20b and D18b (`plans/design-queue.md`, evidence section #audit6 in the "Premove design loop" artifact). Branch `feat/audit6-fixes`. One PR.

## Goal

- D20b: the How sure? toggle starts with neither button pressed. An untouched toggle stores no confidence and keeps the normal return. The calibration line counts only tapped answers. The D20 metric query reports the guessing share and the untouched share.
- D18b: a one-tap end rating (good, fine, hard) on 1 in 5 completed daily sessions, both D18 arms. Never after a card session. The rating is logged with the D18 arm. The D18 guard query compares arms.

## What exists

- D20 (`plans/d20-how-sure.md`): `initPlayer` presets `confidence: "sure"` in the sure arm. `canSetConfidence` reads "confidence is set" as "the toggle is on". `attemptResult` sends the confidence when set.
- The API already accepts a missing confidence and stores NULL. `return_after` gives a NULL confidence the D6 step-3 rule only. `calibration` counts only attempts with a confidence. So the API needs no change for D20b, only tests.
- D18 (`plans/d18-end-on-solve.md`): the first completion of a daily session inside the 14-day trial writes one `end_card` event with the arm. Card and guest sessions write none. `GET /sessions/{id}/end-card` answers 404 without it. The web `EndCard` renders only in the card arm.
- D21 (`plans/d21-name-idea.md`): the post-answer order inside an item is ghost, name chips, then the D17 rule prompt. The end rating sits on the end screen, after every item. So it never competes with them.

## D20b rules

- Player state: `confidence?: Confidence | null`. `undefined` means no toggle (plain arm, which-blunder). `null` means the toggle shows with neither button pressed.
- `initPlayer` sets `null` in the sure arm.
- A tap on a button presses it. A tap on the pressed button clears it back to `null`, so a mis-tap can be undone.
- `attemptResult` sends `confidence` only when it is `sure` or `guess`. So the server stores NULL and logs `confidence: null` in the `how_sure` event.
- A sure miss still needs `confidence === "sure"`. An untouched miss gets no early coach question.
- Copy on the toggle: unchanged labels. The group label stays "How sure?".

## D18b rules

### Which sessions ask

- `asks_rating(session_id)`: true when the first 4 bytes of SHA-256 of `d18b/<session id>`, read as an integer, leave 0 after division by 5.
- Why per session and by hash: about 1 in 5 sessions ask, the same share in both arms. A user who plays daily sees it about once a week. The hash needs no stored state, gives the same answer on reload, and lets the server check the post. 4 bytes keep the share within a hair of 20%. One byte would give 52 of 256.
- Only sessions with an `end_card` event ask. That event exists only for daily sessions completed inside the D18 trial. So card and guest sessions never ask, and every rating has an arm.
- A session already rated stops asking.

### Route

- `GET /sessions/{id}/end-card` adds `ask_rating: bool`.
- `POST /sessions/{id}/end-rating` (new), body `{rating: "good" | "fine" | "hard"}`. `CurrentUser`, owner-filtered through the `end_card` event. 204 on save and on a repeat, which keeps the first. 404 with no end card for the user's session. 409 when the session does not ask.

### Log (event `end_rating`, no migration)

- Props: `session_id`, `day`, `arm` (copied from the session's `end_card` event), `rating`. No personal data.

### Web

- `postEndRating(sessionId, rating)` in `web/lib/session/end-card.ts`. False on any failure.
- `EndCard` renders in both arms. The card arm keeps the hop and tomorrow's board. When `ask_rating` is true, both arms show "How was today's session?" with three buttons: Good, Fine, Hard. `role="group"` with that label. Native buttons, so Tab and Enter work.
- A tap posts once. The buttons go away and a `role="status"` line says "Thanks." A failed post says "Could not save that." and keeps the buttons.
- No motion.

## API

- `api/src/premove/sessions/end_card.py`: `RATING_EVENT`, `RATING_SHARE`, `asks_rating`, `rating_props`.
- `schemas.py`: `EndRating`, `EndRatingBody`, `EndCard.ask_rating`.
- `store.py`: `read_end_card` sets `ask_rating`. `save_end_rating`.
- `router.py`: the new route.
- OpenAPI changes, so regenerate `packages/api-client`.

## Web

- `web/lib/session/player.ts`: the `null` start and the clear on a second tap.
- `web/app/session/item-player.tsx`: the comment on the toggle.
- `web/lib/session/end-card.ts`: `postEndRating`.
- `web/app/session/end-card.tsx`: the rating in both arms.

## Metric queries (growth doc)

1. D20: per sure-arm `how_sure` event, the share of sure, guess and untouched first tries. The design row reads the guessing share. Under 5% suggests users ignore the toggle.
2. D18 guard: per arm, ratings and the share of good, fine and hard. Target: the card arm's good share is not lower than the plain arm's by more than 5 points, and its hard share not higher by more than 5.

## Tests first

- `api/tests/test_session_returns.py` (pure): an untouched miss at step 0 never returns, an untouched step-3 attempt returns at 3 days.
- `api/tests/test_session_how_sure.py` (pure): sure-arm props with no confidence log null.
- `api/tests/test_session_how_sure_routes.py` (DB, CI): a sure-arm attempt with no confidence stores NULL and logs `confidence: null`.
- `api/tests/test_session_end_card.py` (pure): `asks_rating` is stable, near 1 in 5 over 2,000 ids, the props.
- `api/tests/test_session_end_card_routes.py` (DB, CI): a picked session saves one rating with the arm, a repeat keeps the first, a session not picked is 409, another user's is 404, a card session is 404, no sign-in is 401, `ask_rating` turns false after a rating.
- `api/tests/test_authz.py`, `api/tests/test_no_lichess.py`: the new route.
- `web/lib/session/player.test.ts`: the sure arm starts untouched, the result has no confidence, a second tap clears, an untouched miss raises no step.
- `web/app/session/item-player.test.tsx`: neither button pressed at the start.
- `web/app/session/end-card.test.tsx`: the plain arm shows the rating when asked, a tap posts and shows "Thanks.", no rating when not asked.
- `web/lib/session/end-card.test.ts`: `postEndRating` true on 204, false on an error.

## Security

One new route with `CurrentUser`. It finds the session through the user's own `end_card` event. The event lives in `events`, which deletion and export already cover. Props hold ids, a day and fixed labels.

## Dependencies

None.

## Size

Planned: about 70 API lines and 90 web lines. Tests extra.

Built: 107 API lines and 107 web lines added, 17 removed, docstrings included. About 230 in all.

## Checks

- `uv run ruff format --check api`, `uv run ruff check api`, `uv run mypy` on the CI paths.
- `uv run pytest -q --tb=short -p no:cacheprovider` on the pure tests above. DB tests run in CI. Docker stays off.
- `uv run python -m premove.openapi_export packages/api-client/openapi.json`, `npm run generate -w @premove/api-client`.
- In `web/`: `npm run typecheck`, `npm run lint`, `npm run format:check`, vitest on the touched tests.

## Docs

- `docs/product/growth-retention-and-monetization.md`: the D20 share query and the D18 guard query.
- `ARCHITECTURE.md`: the sessions row, if it names the end card routes.
- `docs/product/design-notes.md`, `docs/process/session-log.md`: one dated line each.
- `plans/design-queue.md`: the D20b and D18b rows only.

## Self-review (docs/process/review-checklist.md, plan review)

1. Scope: pass. Only D20b and D18b. D23 to D25 stay queued.
2. Fixed decisions: pass. FastAPI, Postgres, Next.js. No motion added. No LLM.
3. Dependencies: pass. None.
4. License: pass. No GPL code.
5. Security: pass. One new route with `CurrentUser`, owner-filtered. No client database access.
6. Tests: pass. Named above. Pure tests come first.
7. Done means: pass. NULL confidence lands in `attempts` and `how_sure`. Ratings land in `events` as `end_rating` with the arm. The growth doc queries read both.
8. Size: pass. About 160 code lines.
9. No speculative code: pass. One hash rule, one route, one component block.
10. Plain language: pass. Decisions below.
11. Docs: pass. Listed above.

## Decisions for Shrish

1. Ratings only inside the D18 trial? (a) Yes, built: every rating then has an arm, and the guard reads clean arms. (b) Keep asking after the trial as a general health signal. Recommendation: (a) until a general signal has its own row.
2. Can a pressed toggle be cleared? (a) Yes, a second tap clears it, built. (b) No, the first press sticks. Recommendation: (a), a mis-tap would otherwise log a false label.

## Status

Built on `feat/audit6-fixes`. Local checks pass: ruff format and check, mypy, the pure how-sure, returns and end card tests. Web typecheck, lint, format and vitest on `lib/session` and `app/session`. DB tests (how-sure routes, end card routes, authz, no-Lichess) run in CI. The API client is regenerated. Docker stayed off. No screenshots: no local dev server.
