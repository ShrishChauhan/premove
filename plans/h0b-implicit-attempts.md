# Plan: H0b implicit attempts

- Status: done
- Session: H0b (Phase H). Follows H0a (PR #146, #147). Parent plan: `plans/h0-implicit-attempts.md`.
- Task: label each tactic opportunity as found or missed, for fork, pin and hangingPiece.
- Branch: H0b1 `feat/implicit-attempts` (rules and tests), H0b2 `feat/implicit-attempts-run` (sample, runner, card)
- Date: 2026-12-07

## Goal
- A function that turns one dump position, the opponent's move before it and an engine search into zero or more attempts.
- A run over 5,000 sampled players of dump v2 for 2026-10, written as Parquet with a manifest and a data card.

## Rules (H0b1, tests first)
All thresholds come from `premove_chess.move_tags`, so the product and this data share one definition.
1. Opportunity: the opponent's last move had `mover_drop` of 10 or more (`MISTAKE_DROP`), from the Lichess evals of that ply.
2. Critical: `criticality(fen, lines)` on the product line search (10,000 nodes, MultiPV 2) is "critical". So the second-best move loses 10 or more points. Forced positions (one legal move) are not attempts.
3. Themes: `tag_line(board, pv)` on the best line, up to 8 plies, kept to fork, pin and hangingPiece. One row per theme.
4. Found: the played move's `mover_drop` from the Lichess evals is under 5 (`INACCURACY_DROP`). Else missed.
- Why Lichess evals for 1 and 4: they come with the dump and are deeper than 10,000 nodes. The engine only gives what the dump lacks: the second line and the best line's moves.

## Steps (in order, with file paths)

### H0b1: rules
1. `ml/tests/test_implicit_attempts.py`, written first. Fixture positions with kings, built by hand. A fake engine returns fixed lines.
   - Opponent hangs a knight, mover takes it: found, hangingPiece.
   - Same, mover plays elsewhere and loses 20 points: missed.
   - Knight fork available and played: found, fork.
   - Opponent's drop of 8 points: no attempt.
   - Gap of 6 points between the two lines: no attempt. One legal move: no attempt.
   - A best line with two themes gives two rows.
   - A row without an eval before or after (ply 1, final mate): no attempt.
2. `ml/src/premove_ml/implicit_attempts.py`: `THEMES`, `ATTEMPTS_VERSION = "v1"`, `search_pv(engine, fen)` (MultiPV 2 with each line's PV), `attempts(row, prev_row, lines) -> list[dict]`. Uses `think_lines.open_engine`.
3. Checks, diff review, PR, merge.

### H0b2: run
1. Tests first: `sample_players` is fixed for a given input and splits 50/50 by band. Resume skips done shards. Manifest counts per theme and band.
2. `sample_players(dump_dir)`: DuckDB. Per player: games and median `mover_elo`. Players with 10 or more games. Band `low` under 1600, else `high`. First 2,500 per band by md5 of the key.
3. `candidates`: DuckDB with `lag()` over each game, joined to the sample. Python keeps opportunities (rule 1) before any search.
4. Sharded runner as in `think_lines`: 5,000 candidates per shard, 2 engines, lock, `progress.json`, resume, `--limit`, MLflow (experiment `implicit-attempts`).
5. Output `ml/data/attempts/attempts-v1/2026-10/`: `game_id`, `ply`, `split`, `player_id`, `band`, `mover_elo`, `opp_elo`, `played_at`, `theme`, `found`, `gap`, `phase`, `think_s`, `speed`.
6. Slice run on the laptop. Full run after `kaggle_run fetch --job dump`. Estimate: about 500,000 searches at 40 ms on 2 engines, near 3 h.
7. `ml/model-cards/implicit-attempts.md`: attempts per theme and band, found rate per theme and band, players, limits, Reproduce. Glossary entry "implicit attempt". `docs/product/ml-plan.md` H0 row.

## Files to create or change
- H0b1: `ml/src/premove_ml/implicit_attempts.py`, `ml/tests/test_implicit_attempts.py`.
- H0b2: the same two files, `ml/model-cards/implicit-attempts.md`, `docs/reference/glossary.md`, `docs/product/ml-plan.md`, HANDOFF.md, session log.

## Tests (written first for chess logic)
- Listed under each step. `pytest ml/tests -q -p no:cacheprovider` passes.

## Done means (each check has a command and its expected result)
- `uv run --package premove-ml pytest ml/tests -q --tb=short -p no:cacheprovider`: all pass.
- `uv run ruff check ml`, `uv run ruff format --check ml`, `uv run mypy ml/src ml/tests`: clean.
- H0b2 slice: `python -m premove_ml.implicit_attempts --dump-dir <slice> --limit 2000` writes shards and a manifest with counts per theme and band.
- Card has counts for the full month.

## Docs
- Module docstring, data card, glossary, ml-plan H0 row, design-notes line if a rule changes.

## Decisions for Shrish
- None new. Thresholds reuse the product's. Sample size and band follow the H0 plan.

## Risks and things out of scope
- Tactics the opponent did not cause (a slow build-up) are not counted. Lichess puzzles share this bias.
- Lichess evals vary in depth across games. Found and missed rest on them.
- Tag rules have known precision limits (pin F1 0.44 in the theme card). The card reports it.
- Out of scope: other themes, any model (H1), weekly rates (H2).

## New dependencies, services or top-level folders
- None.

## Review (self-review, replaces the Cowork review per Shrish on 2026-12-07)
- Verdict: approve
- Required changes: none.
- Notes: checklist items 1 to 11 pass. Split keeps each PR under 400 lines. H0b2 branches from main after H0b1 merges. The pin tag's low precision is a data-quality risk for H1: H0b2's card must report it per theme.
