# D25 Monday column

Design queue row D25 (`plans/design-queue.md`, evidence section #column). Branch `feat/monday-column`.

## Goal

On Monday in the user's timezone, Today opens with the user's column. The headline is the best certified move of last week, with its board. One paragraph comes from stored facts through templates. One line names an idea to watch. A quiet week gets a short column on one earlier held moment. Other days show nothing. No certified moment shows nothing. No extra notification. Each user gets one arm for 4 weeks, column or plain. Both arms are logged.

## What exists

- `focus.receipt.moment` certifies one owner move: the engine grade and the board detector must agree (D2, D2c, D2d). Held: a piece was under attack, the move is graded good, no piece is loose after it. Missed: a piece is loose after a move graded inaccuracy or worse.
- `concepts.store.rated_games` reads the rated flag from the stored export line (D9). D9 and D22 count only held moments in rated games as proof.
- `focus.store._owner_moves` reads the owner's moves of the newest analyzed games after an instant.
- `users.timezone` defaults to `Etc/UTC`, so the local day needs no setup.
- D22 keeps a 28-day arm per user from the first event day (`sessions.store.first_event_day`).
- D7 builds the reminder text in `push.reminder`. `cue_reminders.kind` has a check on its values.

## Rules (pure, `api/src/premove/focus/column.py`)

- `week_bounds(day, timezone)`: None unless `day` is a Monday. Else the instants of local midnight 7 days before and local midnight of `day`. The week is last Monday to Sunday, local time.
- Candidates: certified moments (`moment`) in the owner's analyzed rated games played inside the week. At most the newest `COLUMN_GAMES = 20` games.
- The headline rule. Only held moments compete. Each is graded good by the engine and certified by the detector. The best one kept the most valuable piece safe: the piece value of the piece under attack (pawn 1, knight and bishop 3, rook 5, queen 9). A free piece taken with the move breaks a tie, by its value. The newest game breaks the rest, then the earlier ply. A miss never heads a column.
- `build_column(week, games, earlier)`:
  - Headline: title "Your move of the week". Paragraph: the D2 receipt sentence, then the week sample. "Across 3 rated games last week, a piece of yours was under attack or left loose 4 times. You held 2 of them."
  - Quiet, no held moment in the week: the newest held moment in the newest 20 rated games before the week. Title "One you held". Paragraph: the D2 receipt sentence only.
  - None when neither exists.
- The idea to watch:
  - The week has missed moments: the piece kind left loose most often, ties to the more valuable kind. "One idea to watch: your knights. 2 of last week's 3 loose pieces were knights." One miss: "Last week's one loose piece was a knight."
  - Else the D2 cue: "One idea to watch: when they move, ask what it attacks."
- `column_arm(user_id)`: `column` or `plain`, from the first byte of SHA-256 of `d25/<user id>`. Even means column.
- `in_trial(first, day)`: true with no event yet, or `day` under 28 days after the first `monday_column` day. Four Mondays.
- `column_shown(arm, first, day)`: the column arm always. The plain arm only after the trial (Decision 1).

Every sentence fills a fixed template with values the engine or the detector certified: the move, the piece, its square, the counts. No LLM.

## API

- `focus/column_store.py` (new, it imports `concepts.store`, which imports `focus.store`):
  - `user_zone(conn, user_id)`.
  - `week_moments(conn, user_id, start, end)`: the certified moments in rated games of the week, newest game first, and the rated game count.
  - `earlier_held(conn, user_id, before)`: the newest held moment in a rated game before the week.
  - `logged_on(conn, user_id, day)`.
- `focus.store._owner_moves` gains an optional `before` bound.
- `GET /focus/column` (`focus/router.py`), `CurrentUser`:
  - Not Monday: `{"column": null}`, nothing logged.
  - Monday: build the column in both arms. The first call of the local Monday writes one `monday_column` event: `day`, `arm`, `in_trial`, `shown`, `kind` (`headline`, `quiet` or null), `games`, `came_up`, `held`. Then return the column when shown.
- Schemas: `MondayColumn` (`kind`, `title`, `played_at`, `speed`, `color`, `move_number`, `move_uci`, `fen`, `paragraph`, `watch`) and `ColumnAnswer`.
- No migration. Events are a table already.
- Regenerate the API client.

## Web

- `web/lib/focus/column.ts`: `getColumn()`. Never throws. Null on failure.
- `web/app/monday-column.tsx`: a `section` labelled by its heading. Eyebrow "Monday column", the title as `h2`, the speed and day line (`receiptHeader`), the read-only `Board` from the user's side with the move marked, the paragraph, the watch line. No motion, so reduced motion needs nothing. The board is the same read-only board the receipt card uses. The text carries every fact, so a screen reader misses nothing.
- `web/app/page.tsx`: `<MondayColumn />` first in the signed-in list, above the start and the receipt.

## The D7 reminder

Not in this build. Naming the column needs a new `kind` value, a migration of the `cue_reminders` check, and the column built inside the cue job. Follow-up row: D25a.

## Audit renderer

`ml/src/premove_ml/column_audit.py`. It reads dump games like the D2 receipt audit and grades each move the same way. Each player's games of the 7 days up to their newest game form one week. Dump games are all rated. It runs `build_column` and writes 30 columns, in seeded order, to `ml/data/column-audit-v1/columns.csv`. Each row has both boards as analysis links, the title, the paragraph, the watch line and every moment of the week, so the counts can be checked. Claude or Shrish then fills `verdict`. Run from the repo root:

    uv run --package premove-ml python -m premove_ml.column_audit --shard <dump shard>

## Metrics

`docs/product/growth-retention-and-monetization.md` gets two D25 queries, by arm, inside the trial:

- Monday starts: the share of logged Mondays with a daily session started that local day.
- Weeks with 3 or more sessions: the share of logged Mondays whose local week (Monday to Sunday) has 3 or more completed daily sessions.

Both split by `kind` too, so the effect reads on weeks with a column to show.

## Tests (first)

- `api/tests/test_focus_column.py`, pure:
  - Week bounds: Monday gives last Monday to this Monday, local midnight, across a DST change. Other days give None.
  - Headline pick: a queen beats a newer knight. A free piece breaks a tie. Newest game breaks the rest. A miss never heads. The headline moment is certified: `moment` returns it as held with the engine grade good.
  - Quiet fallback: no held moment uses the earlier one. Nothing gives None.
  - Copy: headline paragraph and sample, singular and plural. Watch with misses (one, all, some) and without. Quiet copy.
  - Arm stable, both arms over 200 ids, trial edges at 27 and 28 days.
- Same file, database (CI): 401 signed out. Not Monday: null, no event. Monday with a held moment in a rated game: the full column and one event. A second call writes no event. A casual game does not count. Quiet week. Plain arm: null with the event. Another user's games do not count.
- `api/tests/test_authz.py`, `api/tests/test_no_lichess.py`: a case for `GET /focus/column`.
- `ml/tests/test_column_audit.py`: a 2-row week builds one column row.
- `web/lib/focus/column.test.ts`: answer, null, network error.
- `web/app/monday-column.test.tsx`: the column, its heading names the section, nothing on null.

## Dependencies

None.

## Size

About 150 API lines, 90 web lines and 70 ml lines. Tests, generated files and docs extra. If it passes about 400, the web part moves to a second PR.

## Checks

- `uv run ruff format --check`, `uv run ruff check`, `uv run mypy api/src ml/src ml/tests` pass.
- `uv run pytest -q --tb=short -p no:cacheprovider api/tests/test_focus_column.py -k "not db"` and `ml/tests/test_column_audit.py` pass. Database tests run in CI.
- Regenerated `packages/api-client` matches the committed files.
- In `web/`: `npm run typecheck`, `npm run lint`, `npm run format:check` and vitest on the touched files pass.

## Docs

- `ARCHITECTURE.md`: the focus module row names `column`. The web focus row names the column card.
- `docs/product/growth-retention-and-monetization.md`: the D25 queries.
- `docs/product/design-notes.md`, `docs/process/session-log.md`: one dated line each.
- `plans/design-queue.md`: the D25 row only.

## Self-review (docs/process/review-checklist.md, plan review)

1. Scope: pass. Only D25. The D7 naming is a follow-up row, not code.
2. Fixed decisions: pass. FastAPI, Postgres, Next.js. The engine and the detector certify every fact. No LLM.
3. Dependencies: pass. None.
4. License: pass. No GPL code. The board is our own `Board`.
5. Security: pass. One new route with `CurrentUser`. Every query filters by the caller through `linked_accounts` or `events.user_id`. The authz and no-Lichess tests cover it.
6. Tests: pass. Named above. The week window, the headline pick, the quiet fallback and the copy are tested first.
7. Done means: pass. Each check has a command. The audit renderer has a command and an output path.
8. Size: pass, with a split ready if it runs over.
9. No speculative code: pass. One cue, one event, one card.
10. Plain language: pass. Decisions listed below.
11. Docs: pass. Listed above.

## Decisions for Shrish

1. After the 4 weeks. Options: (a) both arms see the column (built, as D22). (b) both stay as they are until the gate is read. (c) nobody sees it, as D18. Recommendation: (a). The column only shows certified facts, and the plain arm loses nothing it had.
2. Rated games only. Options: (a) rated only (built, as D9 and D22). (b) every game. Recommendation: (a). The column is proof, and casual games are where people try things.
3. The quiet column. Options: (a) the newest earlier held moment, titled "One you held" (built). (b) title it "A quiet week". Recommendation: (a). A busy week can have no held moment, so "quiet" could be false.
4. D7 naming the column. Options: (a) follow-up D25a with its migration (built as a note). (b) skip it. Recommendation: (a), once the trial shows the column helps.

## Status

Built on `feat/monday-column`, split in two. The change came to 535 source lines: 460 API and ml, 75 web. Over 400, so the API, the audit renderer and the docs go first. The web card waits on the local branch `feat/monday-column-web`, based on this branch. It moves onto main after this PR merges. No event is logged until the web card calls the route, so the trial starts with the card.

Local checks pass: ruff format and check, mypy, the 27 pure column tests and the 3 audit tests. Web typecheck, lint, format and vitest on the touched files pass on the web branch. Database tests run in CI. The API client is regenerated. Docker stayed off.

The renderer ran on the D2 dump shard: 30 columns, all headlines, in `ml/data/column-audit-v1/columns.csv` (not committed). A random dump sample rarely has two weeks of one player, so it shows no quiet column. The pure tests cover that case. The audit itself is not done yet.

Changes from the plan:
- The quiet column's watch line reads the week too, so a week with misses names the piece. The cue shows only when the week had no miss.
- `focus.store.week_moves` wraps `_owner_moves` with the new `before` bound.
