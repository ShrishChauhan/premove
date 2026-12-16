# D23 Watch the first one

Design queue row D23 (`plans/design-queue.md`, evidence section #worked in the "Premove design loop" artifact). Branch `feat/worked-example`.

## Goal

The first item of a tactics idea new to the user becomes a worked example. The coach plays it in 2 or 3 steps. Each step says what changed on the board. The next item of that idea is the user's. Users above the rating where the idea is basic skip the example. "I know this one" plays the item as usual. Each user and idea gets one arm for 21 days: example or plain. Both arms are logged.

Done means: both arms logged, and the growth doc holds three queries. Solve rate on items 2 and 3 of the idea. Re-test accuracy 3 or more days later. "I know this one" taps under 30% of examples.

## What exists

- `concepts_for` gives an item's cards. The 10 tactics cards come only from the detector (`tag_line`) on the stored solution.
- D21 orders the tactics cards (`name_target`) and holds one sentence per card on what the detector found (`FOUND`). D23 reuses both. So the example names the same card the D21 quiz asks about.
- A card is met (D9) when a played attempt unlocks it. A skip unlocks nothing.
- A skipped attempt stays out of the rating estimate and comes back as a review (`returns.py`).
- D20 and D21 keep a trial per user from the first event, with no migration. D23 copies that.
- `refutationSteps` plays a stored line on a read-only board one ply at a time. The example uses the same board.

## Rules (pure, `api/src/premove/concepts/worked.py`)

### Arm

- `worked_arm(user_id, key)`: `example` or `plain`, from the first byte of SHA-256 of `d23/<user id>/<card key>`. Even means example. One user can hold both arms on different cards.
- `TRIAL_DAYS = 21`. `in_trial(first, day)`: true with no `worked_item` event yet, or `day` under 21 days after the first one. After the trial no card starts an example.
- Daily sessions only. Card sessions (D10) name their idea already. Guests have no events.

### Rating band

`BASIC_ABOVE` gives each tactics card the Lichess-scale rating above which the idea is basic. The source is `docs/product/coaching-and-curriculum.md`: "at ~1200-1800 missed tactics decide most games", basic mates come early, and worked examples help novices and get in the way later. So:

- 1200, the bottom of that band: mate in one, hanging piece.
- 1500, the middle: fork, pin, mate in two, back-rank mate.
- 1800, the top: skewer, discovered attack, double check, trapped piece.

The user's rating is the median of the newest 20 game ratings on the Lichess scale, as the planner reads them. No rated game means no skip. The doc gains this table in its curriculum section.

### Which item is the example

- `worked_pick(items, met, started, rating)`: for each item in play order, its asked card (`name_target`). The item starts its card when the card is not met, has no `worked_item` event yet, the rating is at or under the band, and the kind is `puzzle` or `better_move`. The first such item per card is picked. Other kinds have no line to play.
- The route then keeps the picks whose card is in the example arm.

### Log (events, no migration)

`worked_item`: one per new attempt in a daily session on an item whose asked card is in the trial. Props: `session_id`, `item_id`, `day`, `arm`, `concept_key`, `n`, `mode`, `correct`, `skipped`.

- `n = 1` on the item that starts the card, both arms. `mode` is `watched`, `known` or `played`. Only the example arm can send `watched` or `known`.
- `n` counts on for the card's later attempts, for 14 days after its first one. That covers items 2 and 3 and a re-test 3 or more days later.
- The server recomputes the pick at save time. A client cannot start a card the pick does not start.

### Watched attempts

- The web saves a watched example as a skipped attempt with `worked: "watched"`. It unlocks nothing, stays out of the estimate, and returns later as a review.
- No D17 rule prompt: the prompt needs a correct attempt. No D21 quiz: it needs one too. The D21 `idea_seen` event skips watched items.
- "I know this one" plays the item as usual and sends `worked: "known"`. That is now the user's item, so D17 and D21 apply.

## API

- `concepts/worked.py`, pure, as above.
- `sessions/schemas.py`: `WorkedExample` (`concept_key`, `idea`), `TodayItem.worked`, `AttemptBody.worked` (`watched` needs a skip and no hint).
- `sessions/store.py`: `rating_median(conn, user_id)`, `worked_seen(conn, user_id)`.
- `sessions/router.py`: `GET /sessions/today` fills `worked` on the way out, so cached entries get it.
- `sessions/progress.py`: `save_attempt` logs `worked_item` before it unlocks cards. `worked` stays out of `attempts`.
- No new route. Regenerate `packages/api-client`.

## Web

- `web/lib/concepts/worked.ts`, pure: `workedSteps(epd, solution, idea)`. One step per user move with its reply, at most 2. The second takes the rest of the line. Then one step with the idea line. So 2 or 3 steps.
- Move copy from the stored line only: "Knight from e5 to f7, taking the rook, with check." The reply: "Black answers: king from g8 to h8." Mate and promotion say so. The idea step is the API's `idea`, the detector sentence.
- `web/app/session/worked-card.tsx`: heading "Watch the first one". A read-only board with the last move marked. The step text in a `role="status"` region. Buttons: Next step, then Continue. "I know this one" until the last step. Native buttons, so Tab, Enter and Space work. Focus stays on the step button. Steps swap with no animation, so reduced motion needs nothing.
- `web/app/session/session-run.tsx`: an item with `worked` shows the card first. Continue saves the skipped attempt and moves on. The end screen does not count it as a miss. "I know this one" opens the item player and adds `worked: "known"` to its attempt.

## Metric queries (growth doc)

1. Items 2 and 3: `worked_item` with `n` in 2 and 3, unskipped, correct share per arm.
2. Re-test: per user and card, the first `worked_item` with `n > 1` 3 or more days after `n = 1`. Correct share per arm.
3. Known taps: example-arm `n = 1` events with `mode = 'known'` over all example-arm `n = 1` events. Guard: under 30%.

## Tests first

- `api/tests/test_concepts_worked.py` (pure): the arm is stable, near half over 200 pairs, differs by card for one user. Trial edges at 20 and 21 days. Pick: first item per new card, a met card, a started card, a non-line kind, a non-tactics item, a rating above the band, at the band and with none. Band: every tactics card has one. The watched body rule.
- `api/tests/test_session_worked_routes.py` (DB, CI): today carries `worked` on the first new-card item in the example arm only. A watched attempt logs `n = 1` with `watched`, unlocks nothing, logs no `idea_seen`. The next item of the card logs `n = 2`. A plain-arm attempt logs `played` and unlocks. A rating above the band gives no `worked` and no event.
- `web/lib/concepts/worked.test.ts`: steps for a one-move line, a two-move line with a reply, a long line, check, capture, mate, promotion, an illegal line.
- `web/app/session/worked-card.test.tsx`: steps advance with Next step, the status region reads each step, Continue calls back with `watched`, "I know this one" calls back with `known`.

## Security

No new route. `GET /sessions/today` and the attempt route keep `CurrentUser`. Every new query filters by the caller's `user_id`. The server recomputes the arm and the pick. `worked` is a two-value literal.

## Dependencies

None.

## Size

Planned: about 190 API lines and 200 web lines. Tests and generated files extra. One PR.

Built: about 250 API lines (`worked.py` 120) and 180 web lines, docstrings and comments included. About 330 without them. Kept as one PR, as D21 did. A split is unsafe: the API alone would start each user's cards with no example on screen. The example arm would then log played first items, and the trial would read wrong.

## Checks

- `uv run ruff format --check api`, `uv run ruff check api`, `uv run mypy` on the CI paths.
- `uv run pytest -q --tb=short -p no:cacheprovider api/tests/test_concepts_worked.py`. DB tests run in CI. Docker stays off.
- `uv run python -m premove.openapi_export packages/api-client/openapi.json`, `npm run generate -w @premove/api-client`.
- In `web/`: `npm run typecheck`, `npm run lint`, `npm run format:check`, vitest on the touched tests.

## Docs

- `docs/product/growth-retention-and-monetization.md`: the three queries.
- `docs/product/coaching-and-curriculum.md`: the band table.
- `ARCHITECTURE.md`: the concepts row names the worked example.
- `docs/product/design-notes.md`, `docs/process/session-log.md`: one dated line each.
- `plans/design-queue.md`: the D23 row only.

## Self-review (docs/process/review-checklist.md, plan review)

1. Scope: pass. Only D23. Positional cards and card sessions stay out.
2. Fixed decisions: pass. The stored engine line and the detector decide every word. No LLM. Reduced motion needs nothing.
3. Dependencies: pass. None.
4. License: pass. No GPL code.
5. Security: pass. No new route, owner-filtered queries, server-side pick.
6. Tests: pass. Named above. Pure tests for the arm, the pick, the band and the step copy come first.
7. Done means: pass. `worked_item` lands in `events` for both arms. The growth doc reads it.
8. Size: pass. About 390 code lines.
9. No speculative code: pass. One module, one event, one card.
10. Plain language: pass. Decisions below.
11. Docs: pass. Listed above.

## Decisions for Shrish

1. Which ideas get an example? (a) The 10 tactics cards, recommended: the detector certifies each, and D21 has a sentence for each. (b) Also middlegame and practical cards. They come from tags, with no line to explain. Built: (a).
2. What does a watched example save? (a) A skipped attempt, recommended: the session completes, the card stays unmet until the user plays one, and the item returns later as a review. (b) A new attempt column. That needs a migration for one flag. Built: (a).
3. Must the session hold a second item of the idea? (a) No, recommended: the next item of the idea is the user's, today or later. (b) Yes: fewer examples, since daily sessions mix ideas. Built: (a).

## Status

Built 2026-12-16 on `feat/worked-example`. Local checks pass: ruff format and check, mypy on the CI config, the 15 pure worked tests. Web typecheck, lint, format and vitest on `lib/concepts`, `lib/session` and `app/session`. DB tests (`test_session_worked_routes`) run in CI. The API client is regenerated. Docker stayed off. No screenshots: no local dev server.

Changes from the plan: none.
