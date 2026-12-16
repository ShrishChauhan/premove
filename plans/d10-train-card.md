# D10 Train a card

Design queue row D10 (`plans/design-queue.md`, evidence section #train in the "Premove design loop" artifact). Branch `feat/train-card`.

## Goal

A met card on the Collection page gets a button "Train this, 3 minutes". It starts 4 positions of that idea: own-game positions first, then puzzles. It counts as an extra session: one knight hop, no change to the daily session or its rules.

Done means: card sessions are stored as extra sessions with their own kind. The growth doc has a guard query: the daily completion rate does not fall.

## How it works now

- `sessions` holds one daily row per user and local day. The unique key is `(user_id, scheduled_for, guest_upload_id)` with NULLS NOT DISTINCT. A second row on the same day with no guest upload conflicts. That is the one-session-per-day rule.
- Code reads the daily row as `guest_upload_id IS NULL`: `today._read`, the D18 end card in `progress.complete_session`, `focus.store.session_started` (D13), the D14 start query in `push/choices.py` and the D7 cue skip in `push/cues.py`.
- Items carry no stored concept. `concepts.match.concepts_for` decides an item's cards from the detector (`tag_line` on the solution), the move tags and the kind.
- The planner's own-game items come from `fresh_moves` (newest 20 analyzed games, not used in 14 days, never solved) through `conversion_misses`, `better_moves`, `anything_here` and `which_blunders`.
- `week.load_week` counts every completed session as a hop. A card session hops with no change there.

## Kind: a new column (migration)

`sessions.concept_key text NULL`. Set on a card session, NULL on daily and guest sessions. So the kind reads from the row: guest when `guest_upload_id` is set, card when `concept_key` is set, else daily.

- Check `one_kind`: `guest_upload_id IS NULL OR concept_key IS NULL`.
- The unique key becomes `(user_id, scheduled_for, guest_upload_id, concept_key)`, NULLS NOT DISTINCT. One daily row per day stays. One card row per card per day.
- No FK to `concepts`: a deleted card must not turn a card session into a daily one.
- Downgrade deletes card sessions first, so the old key returns.

Every daily read above adds `concept_key IS NULL`. Without it, `today._read` would find two rows on a day with a card session.

## Item rule (pure, `api/src/premove/sessions/card.py`)

- `CARD_ITEMS = 4`.
- `card_items(key, moves, puzzles, target)`:
  1. Own games: the conversion, better-move and anything-here items of `moves`. Newest game first, then lower ply. Kept when `concepts_for` names `key`. Which-blunder is left out: its solution is the played mistake, not the idea.
  2. Puzzles: nearest `target` first, then puzzle id. Kept when `concepts_for` names `key`. Lichess themes alone never count.
  3. No position twice. All items get the `core` role.
  4. The first 4. Fewer than 4 gives an empty list.
- `CARD_THEMES`: card key to Lichess theme, the inverse of `THEME_CARDS`. Practical and middlegame cards have no puzzle theme, so only own games fill them.

## Store (`sessions/store.py`)

- `card_puzzles(conn, user_id, theme, day)`: the core target from the rating estimate, then the 20 puzzles nearest it with `theme`, minus puzzles in the user's sessions of the last 180 days. The `themes` GIN index serves it.
- `save_session` takes `concept_key`, default None. The ON CONFLICT names the new key.

## Route

`POST /sessions/card`, body `{concept_key}`. `CurrentUser`. Returns `TodaySession`.

- 404 for a key outside `CARD_KEYS`.
- The user's card row for this card and local day comes back as stored: scheduled, started or completed.
- Else it builds one in a savepoint. Fewer than 4 positions answers `status: "empty"` and saves nothing. A parallel build that wins is read back.
- Start, attempts and complete use the existing routes. A card session never writes a D18 end card.

## Web

- `web/lib/session/api.ts`: `startCardSession(key)`, same result shape as `fetchToday`.
- `web/app/train/page.tsx` and `train-client.tsx`: reads `?card=` inside Suspense, posts, then plays with `SessionRun`. Empty: "Fewer than 4 positions of this idea yet. Play a few games, then try again." Completed: "You trained this card today." A heading prop on `SessionRun` names the card: "Train: Fork, 4 positions".
- `web/app/collection/collection-client.tsx`: met cards get a link "Train this, 3 minutes" to `/train?card=<key>`. Locked cards get none. The button stays on every met card. The count needs a full candidate scan, so the train page says so plainly instead (Decision 1).
- Motion: none new. `SessionRun` already respects reduced motion.

## Guard query (growth doc)

Daily completion rate: completed daily rows over all daily rows. A daily row exists once the user opens the app that day. Weekly, 4 weeks before and after release. Plus the same rate per user, for users with a card session, in the 14 days before and after their first one. The guard fails when either rate falls past its pre-release week-to-week range. The D13, D14 and D18 queries add `concept_key IS NULL` so they keep reading daily rows only. The D4 short-session query reads all completed sessions: card sessions are short by design, so it splits by kind.

## Tests first

- `api/tests/test_session_card.py` (pure): own games first then puzzles, newest game first, 4 items, concept match from the detector only (a puzzle with the Lichess theme and no detector match stays out), which-blunder left out, no position twice, fewer than 4 gives empty, a practical card fills from own games only.
- `api/tests/test_session_card_routes.py` (DB): 401 signed out, 404 unknown card, empty with fewer than 4 and nothing saved, a build with 4 items and `concept_key` set, a repeat returns the same row, today's daily session still builds and reads on the same day, completing the card session writes no end card and adds one hop, another user's card session is 404 on start.
- `api/tests/test_authz.py`: the new route.
- `web/app/train/train-client.test.tsx`: empty text, completed text, the heading on the intro.
- `web/app/collection/collection-client.test.tsx`: the link on a met card only.

## Security

`CurrentUser` on the route. Every query filters by `user_id`. No new table: deletion and export cover `sessions`.

## Dependencies

None.

## Size

Planned: about 180 API lines (migration 45), 110 web lines. Tests and generated files extra. One PR.

Built: about 320 API lines (migration 55) and 150 web lines, docstrings included. Over 400 by about 15%. Kept as one PR, as D18 did: the route alone has no screen, and the page alone has no route. The daily-read filters in five modules are part of the same rule.

## Checks

- `uv run ruff format --check api`, `uv run ruff check api`, `uv run mypy` on the CI paths.
- `uv run pytest -q --tb=short -p no:cacheprovider api/tests/test_session_card.py`. DB tests run in CI.
- `uv run python -m premove.openapi_export packages/api-client/openapi.json`, `npm run generate -w @premove/api-client`.
- In `web/`: `npm run typecheck`, `npm run lint`, `npm run format:check`, vitest on the touched tests.

## Docs

- `docs/product/growth-retention-and-monetization.md`: the guard query and the `concept_key` filters.
- `docs/reference/schema-v1.md`: the new column, check and key.
- `ARCHITECTURE.md`: the sessions row, the web collection row and a train row.
- `docs/product/design-notes.md`, `docs/process/session-log.md`: one dated line each.
- `plans/design-queue.md`: the D10 row only.

## Self-review (docs/process/review-checklist.md, plan review)

1. Scope: pass. Only D10. D11 ghost moves, D17 rules and D19 stay out. The item player's re-test code is untouched.
2. Fixed decisions: pass. FastAPI, Postgres, Next.js. The detector decides the concept. No LLM.
3. Dependencies: pass. None.
4. License: pass. No GPL code.
5. Security: pass. One route with `CurrentUser`, owner-filtered queries.
6. Tests: pass. Named above. The pure item rule tests come first.
7. Done means: pass. The route test checks `concept_key` on the row. The growth doc holds the guard query.
8. Size: pass with a note. Planned near 290 code lines. Built near 470, see Size.
9. No speculative code: pass. One column, one rule, one route.
10. Plain language: pass. Decisions below.
11. Docs: pass. Listed above.

## Decisions for Shrish

1. Hide the button or say so? (a) Show it on every met card and say plainly on the train page when fewer than 4 positions exist, recommended. Counting positions per card costs a detector pass over 20 games on each Collection load. (b) Count on load and hide. Built: (a).
2. How many card sessions? (a) One per card per local day, recommended. A repeat open resumes it or says it is done. (b) Any number. That needs a looser unique key. Built: (a).
3. Should a card session stop the day's reminder? (a) No, recommended. The reminder is for the daily session. (b) Yes. Built: (a).

## Status

Built on `feat/train-card`. Local checks pass: ruff format and check, mypy, the 10 pure card tests, web typecheck, lint, format and vitest on the touched files. DB tests (card routes, schema, authz, no-Lichess) and the migration round trip run in CI. The API client is regenerated. Docker stayed off. No screenshots: no local dev server.

Changes from the plan: `card_session` lives in `today.py`, beside the daily read it shares. `store._fresh_puzzle` is shared by the daily pool and the card pool. The D7 metric query also gained the `concept_key` filter.
