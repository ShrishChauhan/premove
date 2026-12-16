# Plan: G7, similarity keys

- Status: part 1 merged 2026-12-16 (PR 235). Part 2 built 2026-12-16. PR open, waits for review.
- Row: G7 in `plans/phase-g-h-rows.md`. Deps: G5 (detectors, G5c structures).
- Branch: `feat/similarity-keys` (part 1). Part 2 branches from main after part 1 merges.
- Date: 2026-12-16

## Goal
- Store similarity keys for every catalog puzzle in Postgres: theme, structure class, material signature, phase. The rating window is a query filter.
- Retrieve sibling puzzles for a position. Count how often the user missed the same idea in real games. Say it in one coach memory line from stored facts.
- Done means: 30 sibling queries audited, the memory line has tests, no new dependency.

## How items and puzzles are picked now
- `lichess_puzzles` holds the filtered catalog (1.68M rows). `premove.puzzles.load` upserts it from the `ml` export.
- The planner copies a picked puzzle into `items`. Own-game items come from `move_analysis` (D4, D10).
- Puzzles are picked by rating near the core target and by Lichess theme (`card_puzzles`, D10). Cards come from our detector only (`concepts.match`).
- No similarity exists. Nothing finds "another position like this one".

## Split
The whole row is about 750 changed lines. Two PRs:
1. Part 1 (this PR): the key function, the `puzzle_keys` table, the backfill and the audit.
2. Part 2 (after merge): sibling retrieval, recurrence counts, the memory line and its route.

## Key design (`packages/chess-core-py/src/premove_chess/similarity.py`, new)
- Pure function `similarity_keys(board, line) -> Keys`. The solver is the side to move. `puzzle_keys(fen, moves)` plays `Moves[0]` first, like `tag_puzzle`.
- It reuses the detectors, so keys and cards never disagree:
  - `themes`: `themes.tag_line` on the solution line, sorted. Lichess labels never set it.
  - `structures`: `structures.structures` (G5c), as `<kind>:own` or `<kind>:enemy` from the solver's side.
  - `material`: queens, rooks and minors per side, solver first, such as `QRRMMvQRRMM`. Pawns and kings are left out, so near-equal middlegames match.
  - `phase`: endgame with 6 or fewer queens, rooks and minors in all. Else opening up to move 12, else middlegame. Board only, because a puzzle has no game for the Lichess division. Own-game callers set `fullmove_number` from the ply.
- `KEYS_VERSION = 1`. Bump it on any rule change here or in a reused detector.
- One call costs about 1 ms (20k catalog sample: 20.6 s).

## Storage (migration, new table `puzzle_keys`)
A separate table, not new columns. `load.py` copies whole rows with `SELECT *` and `LIKE lichess_puzzles`. New columns would break it.

| Column | Type | Rule |
|---|---|---|
| puzzle_id | text | Primary key. References `lichess_puzzles`, cascade on delete |
| themes | text[] | Detector themes, sorted. GIN index |
| structures | text[] | Structure classes from the solver's side |
| material | text | Check `material_shape`: `^Q*R*M*vQ*R*M*$` |
| phase | text | Check `phase_known`: opening, middlegame or endgame |
| version | smallint | `KEYS_VERSION` of the rules. At least 1 |

- Index `ix_puzzle_keys_material_phase` on `(material, phase)` serves the part 2 query.
- A puzzle row is shared data. No user data, so deletion and export do not change.

## Backfill (`api/src/premove/puzzles/keys.py`, new CLI)
- `uv run --package premove-api python -m premove.puzzles.keys [--batch 2000] [--limit N]`.
- Reads puzzles with no key row or an older `version`, in `puzzle_id` order, one batch at a time.
- Computes keys in Python, then upserts the batch. One transaction per batch, so a stop loses one batch and a rerun resumes.
- A puzzle whose line is illegal gets no row. The run prints the count of skipped puzzles.
- One process. No worker, because the catalog load is a CLI too, and the backfill follows it at deploy.
- The full catalog takes about 30 minutes on one core. The laptop runs `--limit`.
- `load.py` gains one line in its docstring: run the backfill after a load.
- Lichess never changes a puzzle's line, so a reload does not reset keys.

## Retrieval query (part 2, audited here)
Siblings of a seed with keys `S`, for a target rating `t`:

```sql
SELECT k.puzzle_id
FROM puzzle_keys k JOIN lichess_puzzles p USING (puzzle_id)
WHERE k.themes && :themes AND k.phase = :phase
  AND p.rating BETWEEN :t - 200 AND :t + 200
  AND k.puzzle_id <> :seed
ORDER BY 2 * (k.themes = :themes)::int + (k.material = :material)::int
         + (k.structures && :structures)::int DESC,
         abs(p.rating - :t), k.puzzle_id
LIMIT 10
```

- A seed with no detector theme has no siblings.
- Part 2 also drops puzzles from the user's sessions of the last 180 days, as `card_puzzles` does.

## Recurrence and memory line (part 2)
- `recurrence(moves, keys)`: the user's mistakes and blunders in the newest 50 analyzed games whose best-line keys share a theme with the seed. Pure over loaded rows. Keys come from `move_analysis.epd` and the first engine line.
- `memory_line(title, count, games, last_move)` template, no LLM:
  - count 2 or more: "Fork: you missed this idea in 3 of your last 50 games. The latest was move 23."
  - count 1: "Fork: you missed this idea once in your last 50 games, on move 23."
  - count 0: no line.
- The title is the concept card title of the first shared theme (`THEME_CARDS`).
- No screen holds a coach memory line today. Part 2 returns it from `GET /items/{item_id}/memory` with `CurrentUser`. The route answers 404 unless the item is in one of the user's sessions. The screen waits for the design rows.
- Part 2 regenerates the API client.

## Steps (part 1, tests first)
1. `packages/chess-core-py/tests/test_similarity.py`, then `similarity.py`.
2. Model `PuzzleKeys` and a hand-written migration on the single head. Merge origin/main first.
3. `api/tests/test_puzzle_keys.py` (DB): the backfill fills missing rows, skips current ones, recomputes an old version, skips an illegal line, and the checks reject a bad material and phase.
4. `keys.py`.
5. Audit: 30 seeds, top sibling each, judged on the board. Result below.

## Size (part 1)
- Built: 315 lines of code (keys 95, migration and model 90, backfill 123, two small edits) and 216 of tests. Docs extra.

## Dependencies
- None. python-chess, SQLAlchemy and asyncpg are in use.

## Docs
- `docs/reference/schema-v1.md`: the `puzzle_keys` table.
- `ARCHITECTURE.md`: the puzzles module row and the chess-core-py row.
- `docs/product/design-notes.md` one line, `docs/process/session-log.md` one line.
- `plans/phase-g-h-rows.md`: the G7 state.

## Done means (part 1)
- `uv run pytest packages/chess-core-py/tests -q -p no:cacheprovider` passes.
- `uv run ruff format --check .`, `uv run ruff check .` and `uv run mypy ml/src ml/tests packages/chess-core-py api` pass.
- `uv run alembic upgrade head --sql` prints the new table. CI runs upgrade, downgrade, upgrade and `test_models_match_migration`.
- CI runs the DB tests. Docker stays off on the laptop.

## Self-review (docs/process/review-checklist.md)
1. Scope: row G7 only. Part 2 waits for its own PR. Pass.
2. Fixed decisions: Postgres, Python, no client database access. Pass.
3. Dependencies: none. Pass.
4. License: detectors are ours. The phase rule is a common piece count, no code copied. Pass.
5. Security: part 1 adds no endpoint. Part 2's route uses `CurrentUser` and an owner filter. Pass.
6. Tests: named above. Key tests come first. Pass.
7. Done means: commands named. Pass.
8. Size: split in two. Part 1 is 315 code lines plus 216 test lines. Pass, flagged.
9. No speculative code: the material and phase index serves the planned query. Pass.
10. Plain language: pass. Decisions below.
11. Docs: named. Pass.

## Decisions for Shrish
1. Keys in a new table or new columns. Recommendation: a new table. The loader stays untouched.
2. Backfill as a CLI or a worker task. Recommendation: a CLI after the load, like the load itself.
3. Phase from the board or from the Lichess phase label. Recommendation: the board. Own-game moves need the same rule, and the board agrees with the label on 96.6% of 20k puzzles (every endgame agrees).

## Audit (30 sibling queries, 2026-12-16)

- Method: a stable 20k sample of the catalog (DuckDB, ordered by hash of the puzzle id), keyed with `puzzle_keys`. 30 seeds with a detector theme, picked by SHA-256 of `g7/<id>`. The retrieval rule above, in Python over the sample, with the seed rating as the target. Claude read each seed and its top sibling on the board with the solution in SAN. The script stays outside the repo.
- Sample facts: 57.5% of puzzles have a detector theme, 10% a structure class, 345 material signatures. Phase: 47% middlegame, 47% endgame, 5% opening. The board phase agrees with the Lichess phase label on 96.6% of the 20k.
- Candidates per seed: 13 to 1,223, median about 250. Top sibling score: 3 in 21 queries, 2 in 8, 0 in 1.
- Verdicts. Same idea: the sibling trains the same pattern. Same theme: the detector theme matches, but the pattern differs. Wrong: no shared idea.

| # | Seed | Sibling | Theme | Score | Verdict | Note |
|---|---|---|---|---|---|---|
| 1 | z5vnL | GO73U | pin, skewer | 2 | Same idea | Line attack through the king. Queens on against queens off |
| 2 | zGKg7 | nUFhC | pin | 3 | Same idea | Heavy pieces pin on the king's file |
| 3 | c5C7E | dfpYW | discovered attack, fork | 2 | Same idea | Knight check uncovers an attack, opening |
| 4 | g4I1D | IN7Di | fork, pin | 3 | Same idea | Early queen check wins the h8 or e1 rook |
| 5 | vwnu7 | cFB2e | mate in 2 | 2 | Same theme | Deflection and knight mate against a rook lift mate |
| 6 | SUW6I | mJkMz | fork, hanging piece | 2 | Same idea | A check that also hits an undefended piece |
| 7 | fh9zd | fyaPv | discovered attack, fork | 3 | Same idea | Minor piece check wins material behind it |
| 8 | VxIg3 | vjNS1 | pin | 3 | Same idea | Bishop pins a rook to the king, rook and bishop ending |
| 9 | ydg6T | W33mv | mate in 2 | 3 | Same idea | Queen check, then mate with bishop support |
| 10 | guLxv | WsHmT | mate in 2, skewer | 2 | Same idea | Check, then mate on the back rank taking a rook |
| 11 | ScJaj | EsWev | back-rank mate, mate in 2 | 2 | Same idea | Qh7+ and Qh8 mate, mirrored in the sibling |
| 12 | LrfF6 | Rxqxe | discovered attack, fork | 3 | Same idea | A knight capture opens a line onto a big piece |
| 13 | UnKFv | Vjsde | mate in 2 | 3 | Same idea | Queen mates with knight or pawn support |
| 14 | RQCGn | NKuyg | pin | 3 | Same theme | Pawn attacks a pinned bishop against a deflection with a rank check |
| 15 | mTMUj | c24mU | mate in 2 | 3 | Same idea | Check, then a rook mate on the edge |
| 16 | Lq3yv | NxDfo | mate in 2 | 3 | Same theme | Pawn-supported queen mate against a back-rank queen mate |
| 17 | KkjGl | 2UqaA | mate in 2 | 3 | Same idea | Opening king hunt, check then mate by another piece |
| 18 | 1Bijz | 4a8pj | mate in 2 | 3 | Same idea | Queen check, then queen mate beside the king |
| 19 | qnh7j | OqFhH | mate in 1 | 3 | Same idea | Queen mate in one |
| 20 | OSytW | gfWPh | fork | 3 | Same idea | Knight check forks king and rook, rook and minor ending |
| 21 | 5flat | Qdmwi | hanging piece | 3 | Same idea | Take the undefended piece |
| 22 | BwmiZ | ARi6N | fork, skewer | 2 | Same theme | Rook skewer on the second rank against a knight fork with queens |
| 23 | sHwn0 | VPyFV | discovered attack, hanging piece | 2 | Same idea | A pawn capture uncovers an attack |
| 24 | NNpNf | Jz1oj | discovered attack | 3 | Same idea | Rook check, then the queen takes the queen |
| 25 | 6VRjr | VTWwk | discovered attack | 3 | Same idea | Queen check, rook trade, queen wins a loose piece |
| 26 | Hubuz | Zketk | fork, pin | 3 | Same idea | Queen trade, then a rook tactic wins material |
| 27 | Hodb5 | RCKrL | back-rank mate | 0 | Same idea | Back-rank mate after a forced block. Theme sets differ |
| 28 | lXv3N | CAPdS | mate in 1 | 3 | Same idea | Early queen mate with a capture |
| 29 | Y7MBJ | 3coJj | hanging piece | 3 | Same idea | Win an undefended piece in the middlegame |
| 30 | DLgEw | Cs8tU | fork | 3 | Same idea | Double attack on the queen and the back-rank rook |

- Result: 26 same idea, 4 same theme with another pattern, 0 wrong. The keys pass the row's audit.
- Seen: mate-in-2 seeds match on the theme alone, and the pattern varies (2 of the 4). A mating-piece key could fix it. Left for H6, which compares the keys with embeddings.
- Seen: material often differs at score 2 (8 queries). The rating window and theme decide first. That is the intended order.

## Part 2 plan (2026-12-16)

- Branch: `feat/similarity-siblings` from main after PR 235. Shrish accepted the three part 1 decisions.
- No migration. `puzzle_keys` and its indexes serve the sibling query. No new dependency.

### Sibling retrieval (`premove.sessions.store.sibling_puzzles`)
- `sibling_puzzles(conn, user_id, seed: Keys, target, day, exclude=None) -> tuple[PuzzleRow, ...]`, one query.
- It sits beside `card_puzzles`, so it reuses the 180-day session filter. G9 calls it from the planner.
- The rule is the audited query: a shared theme, the same phase, a rating within 200 of `target`. Rank by exact theme set 2, same material 1, shared structure 1, then rating distance, then id. Top 10.
- A seed with no theme gets no siblings and no query. `exclude` drops the seed puzzle.
- No route. No screen shows siblings before G9.

### Recurrence and memory line (`premove.puzzles.memory`, pure)
- `recurrence(misses, themes) -> Recurrence | None`. `misses` are the owner's mistakes and blunders in the newest 50 analyzed games, newest first. Each carries the EPD and the first engine line.
- A miss counts for a theme when `tag_line` finds the theme on the miss's first engine line.
- Count per theme: games with one or more such misses. The theme with the most games wins. Ties go to library order. The line then states a count of that one idea, not a sum over themes.
- `last_move` is the move number of the newest miss with that theme.
- `memory_line(title, count, games, last_move) -> str | None`, the plan's templates. One game in the window reads "in your last game".

### Route (`premove.puzzles.router`, new module router)
- `GET /items/{item_id}/memory` returns `ItemMemory {line: str | None}`. `CurrentUser` on the route. 404 unless one of the user's sessions holds the item.
- The seed line: the origin move's first engine line for an own-game item, else the stored solution. The origin move itself does not count, so the line never cites the move on screen.
- The title comes from `concepts.title` of the theme's card (`THEME_CARDS`).
- Queries: the item and its origin line (1), the misses with the game count (1), the title (1, only with a count).
- The G4 build may add an items module. This route lives in the puzzles module, so the two do not clash.

### Tests first
1. `api/tests/test_item_memory.py`, pure: recurrence counts games, not moves. Theme choice, tie order, newest move, excluded origin, illegal lines. Memory line copy for 0, 1 and 3 misses and for one game.
2. `api/tests/test_puzzle_siblings.py`, DB: theme, phase and rating filters, the rank order, the 180-day filter, the seed exclusion, no theme.
3. Route tests in `test_item_memory.py`, DB: 404 for an item outside the user's sessions, a line for an own item.
4. `test_authz.py` and `test_no_lichess.py`: one case each.

### Size (part 2)
- About 230 code lines: memory 70, router and queries 100, siblings 45, two registry lines. Tests extra.

### Docs (part 2)
- `ARCHITECTURE.md`: the puzzles module row.
- `plans/phase-g-h-rows.md`: the G7 row.
- `docs/product/design-notes.md` and `docs/process/session-log.md`: one dated line each.
- The API client: regenerated.

### Done means (part 2)
- `uv run pytest api/tests/test_item_memory.py -q -p no:cacheprovider` passes its pure tests locally. CI runs the DB tests.
- `uv run ruff format --check .`, `uv run ruff check .` and mypy on `api`, `ml/src ml/tests` and `packages/chess-core-py` pass.
- `git diff --exit-code -- packages/api-client` passes after regeneration.

### Self-review (docs/process/review-checklist.md)
1. Scope: G7 part 2 only. Nothing for G9 beyond the store function the row names. Pass.
2. Fixed decisions: engine facts only, no LLM in the line. Postgres, Python. Pass.
3. Dependencies: none. Pass.
4. License: our detectors and templates. Pass.
5. Security: the route uses `CurrentUser` and an owner filter. Authz and no-Lichess cases added. Pass.
6. Tests: named above, written before the code. Pass.
7. Done means: commands named. Pass.
8. Size: about 230 code lines. Pass.
9. No speculative code: `sibling_puzzles` is the row's deliverable and G9's entry point. No siblings route. Pass, flagged.
10. Plain language: pass. One choice below.
11. Docs: named. Pass.

### Choices made (part 2)
1. Count per theme, not over all shared themes. The line names one idea, so its count must be that idea's.
2. The origin move of an own-game item does not count. Otherwise the line cites the move the user is solving.
3. Siblings stay a store function. A route waits for a screen.
