# D21 Name the idea after a solve

Design queue row D21 (`plans/design-queue.md`, evidence section #name in the "Premove design loop" artifact). Branch `feat/name-idea`.

## Goal

After a correct answer, three look-alike chips ask "Which idea was it?". One tap, then the coach says what told them apart. The line comes from the detector rule that tagged the item, never from an LLM. A right name is how the asked card reaches "met" (D9). Each user gets one arm for 21 days: name or plain. Both arms are logged.

Done means: both arms logged, and the growth doc holds three queries. Re-test accuracy on cards new to the user, 3 or more days later. Completion rate and hint step-3 share, each worse by 3 points or less in the name arm.

## What exists

- Daily session items show no idea before the solve. The intro shows the item count. The item player shows the board, the clock, hints and choices. Hint 1 asks a generic coach question ("Which checks and captures do you have?"). No card title, theme or label shows. So the label-free half of the row already holds in daily sessions. Decision 1.
- The idea is named only after an item. The concept-met card says "New card: Fork" the first time a card is met. The D17 rule prompt shows the card title.
- A card session (D10) names its card in the heading: "Train: Fork, 4 positions". That is blocked practice of one named idea by design. D21 leaves card sessions alone.
- `concepts_for` returns the item's cards. Tactics cards come only from the detector (`tag_line`). Middlegame and practical cards come from tags and the kind.
- No concept family or confusion list exists. The curriculum doc's families are positional (imbalances, structures, piece quality). So this plan adds a confusion list for the 10 tactics cards.
- D20 keeps a per-user arm for 21 days from the first event, with no migration. D21 copies that pattern.

## Rules (pure, `api/src/premove/concepts/naming.py`)

### Arm

- `name_arm(user_id)`: `name` or `plain`, from the first byte of SHA-256 of `d21/<user id>`. Even means name.
- `TRIAL_DAYS = 21`. `in_trial(first, day)`: true with no `idea_seen` event yet, or `day` under 21 days after the first one. After the trial nobody gets chips.
- Daily sessions only. Card and guest sessions get no arm.

### Asked card

- Only the 10 tactics cards can be asked. Other cards keep their labels and unlock on play.
- `name_target(keys)`: the first of the item's cards in this order: back-rank mate, double check, skewer, pin, discovered attack, fork, trapped piece, mate in two, mate in one, hanging piece. Specific patterns come before broad ones. A back-rank mate in one asks "back-rank mate", not "mate in one". None when the item has no tactics card.
- The target depends only on the item, so the load and the save agree.

### Look-alikes

- `LOOK_ALIKES` lists 3 ranked look-alikes per card. Example: fork has skewer, discovered attack, pin.
- `name_choices(item_id, keys)`: the target and its first 2 look-alikes that are not among the item's cards. A card the detector also found is never a wrong chip. When fewer than 2 remain, the tactics order fills the gap.
- Chip order: sorted by SHA-256 of `d21/<item id>/<card key>`. The right chip is not always first, and the order is stable across reloads.

### Tell-apart line

- `tell_apart(target, choices)`: one sentence on what the detector found, then one sentence per wrong chip on what that idea needs.
- Each sentence restates the detector rule. Fork found: "One of your pieces hit two targets at once, and you won one of them." Skewer needs: "A skewer needs a big piece to step aside and leave a piece behind it."
- The wrong chips were not found on this line, so no sentence claims a fact the detector did not certify.
- The web leads with "Right: Fork." or "It was Fork." and then the line.

### Met

- Name arm, inside the trial: a new attempt unlocks the item's cards except the asked card. A right name unlocks the asked card. A wrong name or a skipped quiz leaves it locked until a later right name.
- Plain arm: unchanged. A played attempt unlocks every card.

### Log (events, no migration)

- `idea_seen`: one per new attempt in a daily session inside the trial, when the item has an asked card. Both arms. Props: `session_id`, `item_id`, `day`, `arm`, `concept_key`, `new` (the card was not met before this attempt), `correct`, `skipped`.
- `idea_named`: one per named item, from the name route. Props: `session_id`, `item_id`, `day`, `arm`, `concept_key`, `picked`, `right`.

## API

- `concepts/naming.py`, pure, as above.
- `sessions/schemas.py`: `NameQuiz` (`answer`, `choices`, `tell`), `TodayItem.name_quiz`, `NameBody` (`item_id`, `picked`), `NameResult` (`right`, `concept_key`).
- `sessions/store.py`: `first_event_day(conn, user_id, name)`.
- `sessions/progress.py`: `save_attempt` logs `idea_seen` and holds back the asked card in the name arm. `save_name` checks and logs a pick.
- `sessions/router.py`: `GET /sessions/today` fills `name_quiz` on the way out, name arm inside the trial only, so cached entries get it. `POST /sessions/{session_id}/name` saves a pick. `CurrentUser`. 404 for another user's session, 422 for an item the session does not hold or a pick outside the choices. 409 for a card session, the plain arm, after the trial, or an item without a correct attempt. A repeat answers as the first did and logs nothing.
- Regenerate `packages/api-client`.

## Web

- `web/lib/concepts/naming.ts`, pure: `nameLine(quiz, picked, titles)` gives "Right: Fork. ..." or "It was Fork. ...". `nameStep(item, correct, titles)` gives the quiz or nothing.
- `web/app/session/name-card.tsx`: "Which idea was it?" over three chip buttons in a labelled group, and Skip. After a pick the chips lock, the picked one shows `aria-pressed`, the coach line appears in a `role="status"` region and focus moves to Continue. Native buttons, so Tab, Enter and Space work. Nothing animates, so reduced motion needs nothing.
- `web/lib/session/sync.ts`: an optional `name` call in the serial queue. It runs after the item's attempt, so the server sees the correct attempt.
- `web/lib/session/api.ts`: `nameIdea(sessionId, body)`. `session-client.tsx` binds it.
- `web/app/session/session-run.tsx`: after `onDone`, the name step shows first. Then the D17 rule step, then the concept-met cards. In the name arm the asked card is met on a right name only.

### Order with D17

Name first, then the rule. The rule prompt shows the card title, so it would give the name away. A rule written right after naming the idea also starts from the right name. The rule quote shows after the name too, for the same reason.

## Metric queries (growth doc)

1. Re-test accuracy on new cards: per user and card, the first `idea_seen` with `new` true. The first later unskipped `idea_seen` on that card 3 or more days after it. Correct share per arm.
2. Completion: daily sessions on days inside the user's trial, completed over scheduled, per arm. Guard: the name arm is at most 3 points lower.
3. Hint step-3 share: unskipped attempts in those sessions with `hints_used = 3`, per arm. Guard: the name arm is at most 3 points higher.

## Tests first

- `api/tests/test_concepts_naming.py` (pure): the arm is stable, near half over 200 ids, differs from the D20 arm on some ids. Trial edges at 20 and 21 days. Target order (back-rank mate before mate in one, fork before hanging piece, none for non-tactics). Choices: 3 distinct, hold the target, never another card of the item, filled when look-alikes run out, stable order. Every card has a found and a needs sentence. The tell line names each wrong chip and no other card. Met rule: `held_back` gives the target in the name arm only.
- `api/tests/test_session_naming_routes.py` (DB, CI): the today answer carries a quiz in the name arm only. A name-arm attempt logs `idea_seen` and leaves the asked card locked while other cards unlock. A right name unlocks it, a wrong one does not. A repeat logs once. A plain-arm attempt unlocks every card and logs `idea_seen`. A pick outside the choices gives 422, an unsolved item 409, another user's session 404.
- `api/tests/test_authz.py`, `api/tests/test_no_lichess.py`: the new route.
- `web/lib/concepts/naming.test.ts`: the line for a right and a wrong pick, no step when wrong, skipped or without titles.
- `web/app/session/name-card.test.tsx`: three chips in a group, a pick shows the line and calls back, Skip calls back with nothing, focus moves to Continue.
- `web/lib/session/sync.test.ts`: the name call runs in order.

## Security

One new route with `CurrentUser`. Every query filters by the caller's `user_id`. The server recomputes the arm, the target and the choices, so a client cannot unlock a card it did not name. The body is two short fields. Event props hold ids, a day and card keys.

## Dependencies

None.

## Size

Planned: about 230 API lines and 170 web lines. Tests and generated files extra. One PR.

Built: about 360 API lines (`naming.py` 156, `progress.py` 119) and 200 web lines added, docstrings and comments included. About 425 without them. Kept as one PR, as D17 and D20 did. A split is unsafe here: the API alone holds back the asked card in the name arm, with no chips to name it, so those users would stop meeting tactics cards. It would also start each user's trial with no screen. A split would ship PR 1 (API, client) and PR 2 (web) on the same day.

## Checks

- `uv run ruff format --check api`, `uv run ruff check api`, `uv run mypy` on the CI paths.
- `uv run pytest -q --tb=short -p no:cacheprovider api/tests/test_concepts_naming.py`. DB tests run in CI. Docker stays off.
- `uv run python -m premove.openapi_export packages/api-client/openapi.json`, `npm run generate -w @premove/api-client`.
- In `web/`: `npm run typecheck`, `npm run lint`, `npm run format:check`, vitest on the touched tests.

## Docs

- `docs/product/growth-retention-and-monetization.md`: the three queries.
- `ARCHITECTURE.md`: the concepts row names the quiz.
- `docs/product/design-notes.md`, `docs/process/session-log.md`: one dated line each.
- `plans/design-queue.md`: the D21 row only.

## Self-review (docs/process/review-checklist.md, plan review)

1. Scope: pass. Only D21. Card sessions, the D8 voice lint and positional families stay out.
2. Fixed decisions: pass. The detector decides the card and the line. No LLM. FastAPI, Postgres, Next.js. Reduced motion needs nothing.
3. Dependencies: pass. None.
4. License: pass. No GPL code.
5. Security: pass. One route, `CurrentUser`, owner-filtered, server-side checks.
6. Tests: pass. Named above. Pure tests for the arm, look-alikes, copy and met rule come first.
7. Done means: pass. Both events land in `events`. The growth doc reads them.
8. Size: pass. About 400 code lines.
9. No speculative code: pass. One list, one route, two events.
10. Plain language: pass. Decisions below.
11. Docs: pass. Listed above.

## Decisions for Shrish

1. What is the labelled arm? Daily items show no idea before the solve today. (a) The plain arm keeps today's screens, recommended: the test then reads the naming quiz and the met rule. (b) Add a label line above the board in the plain arm, so the test matches the row word for word. That shows half the users a hint they do not get today. Built: (a).
2. Which cards ask? (a) The 10 tactics cards, recommended: the detector certifies each, and they share look-alikes. (b) Also the middlegame and practical cards. They come from tags, not a pattern on the board. Built: (a).
3. Does a wrong name block "met"? (a) Yes, recommended, as the row says: the asked card waits for a right name. Other cards unlock on play. (b) Play still unlocks, and a right name is only logged. Read completion after a week. If it drops, switch to (b). Built: (a).

## Status

Built 2026-12-16 on `feat/name-idea`. Local checks pass: ruff format and check, mypy on the CI config, the 28 pure naming tests. Web typecheck, lint, format and vitest on `lib/concepts`, `lib/session` and `app/session`. DB tests (`test_session_naming_routes`, authz, no-Lichess) run in CI. The API client is regenerated. Docker stayed off. No screenshots: no local dev server.

Changes from the plan: a refused name call (409, 422) is dropped in the sync queue, so an optional pick never stops later saves. `first_how_sure_day` now wraps a shared `first_event_day`.
