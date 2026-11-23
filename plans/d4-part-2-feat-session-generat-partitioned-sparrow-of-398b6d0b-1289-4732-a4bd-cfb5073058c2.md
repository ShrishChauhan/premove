# Plan: D4 part 2, the pure rule planner and the golden session

- Status: built. Cowork changes applied. One PR after the size check (about 1,250 lines, Shrish chose one PR)
- Session: D4 part 2 of 3 (sketch and Cowork review in plans/d4-feat-session-generator-per-keen-orbit-of-0c46cfbd-7338-459c-bf07-c5f356e31414.md)
- Task: Pure functions that turn one user's planner inputs into an ordered session. Golden session test for a fixture user.
- Branch: feat/session-generator-rules (from main, after #76)
- Date: 2026-11-23

## Context
- Part 1 is merged (#76). `lichess_puzzles` exists. `api/src/premove/sessions/` holds only a docstring.
- The planner has no database code in this part. Part 3 writes the store that fills the inputs and saves the output.
- Facts the input types follow:
  - `move_analysis` stores `epd` before the move, `move_uci`, `best_move_uci`, the eval after the move, `classification`, `tags` and `lines`. The eval before the move is `lines[0].eval`. The store passes both evals.
  - Tags are strings such as `phase:endgame`, `motif:hangs-piece`, `criticality:critical`, `missed-mate` (`api/src/premove/games/router.py` `_tags`).
  - `premove_chess` gives `Cp`, `Mate`, `Eval`, `win_chance` and `side_to_move`. The API already imports python-chess in `games/router.py`.
  - `session_minutes` is 5 or 10.
  - `games` has no rating column. Ratings live in the raw export line. Part 3 reads them there (see Risks).

## Goal
- `compose(inputs, minutes, seed)` returns the ordered session: warm-up, core (with the stretch item in 10-minute sessions), close.
- Every rule from phase-d-decisions "Session generator: rules first" has a unit test. The golden test pins the whole output for one fixture user.
- No Docker in any step.

## Design (plain language)
Input types (frozen dataclasses in `types.py`). The store fills them in part 3:
- `MoveRow`: game id, played_at, ply, epd before, move_uci, best_move_uci, eval_before, eval_after, error class, tags.
- `PuzzleRow`: puzzle_id, fen, moves, rating, themes. A pool the store fetched near the target ratings.
- `RatedAttempt`: item rating, correct, created_at. Only attempts on rated items (puzzles).
- `SolvedItem`: item id, epd, solution, last solved at.
- `PlannerInput`: moves, game ratings (newest first), puzzles, attempts, solved items, ids of puzzles already used.

Output type `PlannedItem`: role (`warm_up`, `core`, `stretch`, `close`), kind (`better_move`, `which_blunder`, `anything_here`, `conversion`, `puzzle`, `review`), source (`user_game` or `lichess_puzzle`), epd, solution_uci, themes, origin game id and ply, puzzle_id, rating, item_id (set only when the close item reuses an existing item). Part 3 maps kind and rating to the new `items` columns.

`candidates.py`: one function per source. Each takes `MoveRow`s and returns `PlannedItem`s, sorted by (game id, ply). The sources split the user's moves without overlap where they can:
- `conversion_misses`: mover's win chance before is at least 70 and after is at most 65 (winning to draw or loss). Or before 35 to 65 and after at most 25 (draw to loss). Uses `win_chance`. Solution: the best move. Checked first, so a conversion miss is not also a better-move item.
- `better_moves`: mistakes and blunders whose best move is forcing (capture, check or promotion). Solution: the best move.
- `anything_here`: inaccuracies or worse whose best move is quiet (no capture, check or promotion). Solution: the best move. "Sometimes nothing" in the curriculum means exactly this: no tactic, a quiet move.
- `which_blunder`: blunders. Epd before the move, solution is the played move. D5 shows it among the top engine moves (see Decisions).
- `last_game_moment`: the warm-up. The newest game's worst user move (highest drop, then lowest ply). If that game has no error, its first critical move the user got right, with the played move as solution.
- `puzzle_item(PuzzleRow)`: Lichess FEN is before the opponent's move. Plays `moves[0]` with python-chess. Epd is the position after it, solution is `moves[1:]`.

`difficulty.py`:
- `rating_estimate(game_ratings, attempts)`: median of the newest 20 game ratings (1500 with none). Then an Elo update over the newest 20 rated attempts, oldest first, K = 32. Stateless: every night recomputes from the same window.
- `target_rating(estimate, success)`: `estimate - 400 * log10(success / (1 - success))`. At 0.85 this is the estimate minus 301, the sketch's "minus 300". At 0.50 it is the estimate (stretch).
- `pick_puzzle(pool, target, themes, used, rng)`: keeps unused puzzles within 100 of the target, widens to 200, then 400. Prefers a theme match. Seeded choice among the closest 5. Returns None for an empty pool.

`themes.py`:
- `THEME_MAP`: our tags to Lichess themes. `motif:hangs-piece` and `motif:missed-capture` to `hangingPiece`. `missed-mate` to `mateIn1`, `mateIn2`. `phase:endgame` to `endgame`. `criticality:critical` to `defensiveMove`. Six entries, not more. The map only steers puzzle choice.
- `focus_themes(moves)`: counts tags on the user's inaccuracies or worse, maps them, returns Lichess themes by count, ties by name.

`compose.py`, `compose(inputs, minutes, seed) -> list[PlannedItem]`:
1. `rng = random.Random(seed)`. Candidate lists are sorted first, so the same seed gives the same session.
2. Warm-up: `last_game_moment`. Fallback: an easy puzzle (85 % target minus 200).
3. Core count: 5 for 10 minutes, 2 for 5 minutes (inside the sketch's 4 to 6 and 2 to 3).
4. Own-game core items: take sources in the order conversion, better move, which blunder, anything here, one item per source per round, at most 3 (10 minutes) or 1 (5 minutes). Puzzles at the 85 % target with focus themes fill the rest. An empty source is skipped. If puzzles run out, own-game items fill. If both run out, the session is shorter. The warm-up position is never reused.
5. Stretch (10 minutes only): one puzzle at the 50 % target, placed at core index 2. Never last.
6. Alternate formats: reorder core so no two adjacent items share a kind when another order exists. Deterministic greedy pass.
7. Close: the solved item with the oldest last-solved date (ties by item id). Fallback: an easy puzzle (85 % target minus 300). Sessions end on a win.

## Steps (in order, with file paths)
1. Branch `feat/session-generator-rules` from main. No Docker.
2. Tests first: `api/tests/test_session_difficulty.py` and `api/tests/test_session_candidates.py`. Run them and see them fail on import.
3. `api/src/premove/sessions/types.py`, `difficulty.py`, `themes.py`, `candidates.py`. Run the two test files until they pass.
4. Tests first: `api/tests/test_session_compose.py` (rule tests plus the golden test). Fixtures `api/tests/fixtures/sessions/fixture_user_input.json` (synthetic: 3 games, about 10 move rows, about 15 puzzles, 2 solved items, 25 game ratings, 22 attempts, seed fixed). Every FEN has both kings and every move is legal. A fixture test checks that with python-chess.
5. `api/src/premove/sessions/compose.py`. Run the rule tests until they pass.
6. Write `api/tests/fixtures/sessions/expected_session.json` once with a script in the job tmp dir that calls `compose`. Then check each item by hand against the rules in step 5, and write that check into the test docstring (role, kind, why this item). Commit only after the hand check.
7. Line check: `git diff --stat main`. If code plus tests (JSON fixtures excluded) pass about 450 lines, stop and ask Shrish about a split (Decision 2).
8. Docs step (below). Run `uv run pytest api/tests/test_session_*.py -q --tb=short --basetemp <job tmp>`, the mypy target, `ruff check`, `ruff format --check`.
9. Push `feat/session-generator-rules`, open the PR, confirm CI is green, run /handoff.

## Files to create or change
- Create: `api/src/premove/sessions/types.py`, `candidates.py`, `difficulty.py`, `themes.py`, `compose.py`
- Change: `api/src/premove/sessions/__init__.py` (docstring and exports)
- Create: `api/tests/test_session_candidates.py`, `api/tests/test_session_difficulty.py`, `api/tests/test_session_compose.py`
- Create: `api/tests/fixtures/sessions/fixture_user_input.json`, `api/tests/fixtures/sessions/expected_session.json`
- Change: `ARCHITECTURE.md`, `docs/product/phase-d-decisions.md`, `docs/reference/glossary.md`
- Estimate: about 300 lines of code, 200 of tests, 150 of JSON fixtures.

## Tests (written first for chess logic)
- `test_session_difficulty.py`: median of the newest 20 only, 1500 with no games, a win against a harder puzzle raises the estimate, only the newest 20 attempts count, target at 0.85 is about estimate minus 301, `pick_puzzle` window widening, theme preference, used ids skipped, same seed same pick, empty pool gives None.
- `test_session_candidates.py`: win chance thresholds for conversion (both kinds, and a 60 to 52 drop that is not one), forcing vs quiet best move, a conversion miss is not also a better move, which-blunder solution is the played move, warm-up picks the newest game's worst move, warm-up falls back to a critical correct move, `puzzle_item` plays the first move (side to move flips, solution drops one move), `focus_themes` order.
- `test_session_compose.py`: 10 minutes gives 1 + 5 + 1 with the stretch at core index 2, 5 minutes gives 1 + 2 + 1 with no stretch, no adjacent equal kinds when avoidable, close is a solved item, every fallback (no games, no puzzles, nothing solved), no position twice, same seed same session, a different seed changes the puzzle picks. Golden: `compose(fixture_user_input) == expected_session`.
- Fixture check: every FEN and move in the input fixture is legal (python-chess).

## Done means (each check has a command and its expected result)
- `uv run pytest api/tests/test_session_candidates.py api/tests/test_session_difficulty.py api/tests/test_session_compose.py -q --tb=short --basetemp <job tmp>`: all pass, no Docker running.
- `uv run mypy` (api target from `pyproject.toml`): no errors.
- `uv run ruff check` and `uv run ruff format --check`: clean.
- CI on the PR is green.

## Docs (what this change updates)
- Docstrings on every public function, with the thresholds and why.
- `ARCHITECTURE.md`: `sessions` row: "Pure rule planner (D4 part 2). Store and job in part 3."
- `docs/product/phase-d-decisions.md`: a short "Planner rules" list: core counts, conversion thresholds, K = 32, theme map, which-blunder format.
- `docs/reference/glossary.md`: "Conversion miss" and "Stretch item" if missing.

## Steps that need Docker
- None. The tests use no database fixture. Part 3 needs Docker.

## Decisions for Shrish (plain language: options, recommendation, why)
1. "Which move is the blunder" format. A (recommended): show the position before the user's blunder. The user picks the blunder among the played move and the top engine moves. Solution is the played move. B: show several moves of the game and ask which one was the blunder. A fits the `items` row (one position, one solution) and D5 can build the choices from `move_analysis.lines`. B needs a move sequence in the item.
2. PR size. Recommended: one PR. Code plus tests are about 500 lines, the JSON fixtures about 150 more. If code plus tests pass 450, split `compose.py` and the golden test into part 2b. Splitting earlier makes the first PR untestable end to end.
3. Core count. Recommended: fixed 5 (10 minutes) and 2 (5 minutes). A fixed count keeps the golden session stable. Scaling by the user's past item times waits for D5 data.
4. Conversion thresholds. Recommended: winning means at least 70 % win chance, a draw means 35 to 65 %, lost means at most 25 %. They are first guesses on the win chance scale. Stricter bands give fewer items.

## Risks and things out of scope
- Game ratings are not stored in a column. Part 3 reads the user's rating from `game_exports.body` (`players.<color>.rating`) for the newest 20 games, or adds a column. Part 3's plan decides.
- The golden file is written by the code it tests. The hand check in step 6 and the rule tests guard against pinning a bug.
- Thresholds are first guesses. D5 attempt data tunes them.
- The rating estimate mixes speeds: a blitz and a rapid rating count the same. Attempts correct it (Cowork review).
- Out of scope: the database store, item columns, the Taskiq job (part 3), the session player and hint templates (D5), skill mastery and report cards as inputs (no fixed skill keys yet).

## New dependencies, services or top-level folders
- None. Uses `premove_chess` and python-chess, already API dependencies. `random` and `statistics` are stdlib.

## Review (Cowork, 2026-11-24)

Verdict: approved with changes. Checklist items 1 to 11 pass. The planner has no database code, every rule has a test, and the golden file is hand-checked before commit. The sources split moves without overlap, and `target_rating` turns the 85 % rule into a formula instead of a guess.

### Required changes
1. Keep the stretch item in place. Step 6 (alternate formats) runs after step 5 places the stretch item. The reorder must keep the stretch item at core index 2, and it must never be last. Add one compose test that checks the stretch position after the reorder, with a core where the reorder would otherwise move it.
2. Warm-up difficulty, Decision 5 below. The curriculum says the warm-up is "a moment from the user's last real game", taking 1 to 2 minutes. The newest game's worst move can be the hardest position of the week. Implement the accepted rule, and change the warm-up test to match.
3. Mixed speeds. Game ratings differ by speed: a blitz rating and a rapid rating are not the same number. Keep the median of the newest 20 games for now, as accepted in D4 part 1. Add one line to Risks and to the "Planner rules" list in `phase-d-decisions.md`: the estimate mixes speeds, and attempts correct it.

### Decisions
1. Accepted A: one position before the blunder. The user picks among the played move and the top engine moves.
2. Accepted: one PR. Split only if code plus tests pass about 450 lines, as step 7 says.
3. Accepted: a fixed core of 5 (10 minutes) and 2 (5 minutes).
4. Accepted: winning means at least 70 %, a draw means 35 to 65 %, lost means at most 25 %.
5. Added by Cowork. Warm-up pick. Recommended and accepted: from the newest game, take the user's inaccuracy or worse whose best move is forcing (capture, check or promotion), with the highest drop. Fallbacks, in order: the newest game's worst move, then the first critical move the user got right. Why: a forcing best move is quicker to see, so the session starts with a likely win and the warm-up stays near 1 to 2 minutes.
