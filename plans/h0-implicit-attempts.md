# Plan: H0 implicit attempts

- Status: done
- Session: H0 (Phase H, ML track 2). Split into H0a and H0b.
- Task: extract implicit tactic attempts from Lichess dumps, found or missed, for fork, pin and hanging piece.
- Branch: H0a `feat/implicit-attempts-dump`, H0b `feat/implicit-attempts`
- Date: 2026-12-07

## Goal
- Turn real games into learner data. Each position where a tagged tactic was available becomes one attempt: found or missed.
- Cover players rated 800 to 1600 too. E4 kept only 1600 and up.
- Feed H1 (learner models) and H2 (transfer noise). Both need a player key, so attempts carry one.

## Definitions (H0b, tests first)
- Opportunity: the opponent's last move dropped their own win chance by 10 points or more (`MISTAKE_DROP`). This is how Lichess builds puzzles: a position after a mistake.
- Puzzle-like: the product line search (10,000 nodes, MultiPV 2, ADR 0012) gives a gap of 10 or more win-chance points between the two best moves (`CRITICAL_GAP`). Only one move works.
- Tagged: `premove_chess.themes.tag_line` on the position and the best line (up to 8 plies of PV) names fork, pin or hangingPiece.
- Found: the played move loses under 5 win-chance points against the Lichess eval before it (`mover_drop` below `INACCURACY_DROP`). Else missed. With a 10-point gap, only the best move or an equal one passes.
- Lichess evals decide opportunity and outcome. The product engine decides the line and the themes. Both are deterministic for a given dump and engine build.

## Steps (in order, with file paths)

### H0a: dump v2 with player keys and the 800 band (launch the long Kaggle job first)
1. Tests first in `ml/tests/test_dump_extract.py`: a game with both players at 800 to 1599 is kept, one at 799 fails `rating`. Rows carry `mover_id` and `opp_id`. The key is the same for one player as White and as Black, and ignores case.
2. `ml/src/premove_ml/dump_extract.py`: `POSITIONS_VERSION = "v2"`, `MIN_ELO = 800`, filter text. New columns `mover_id`, `opp_id`: first 16 hex chars of md5 of the lowercased username. A key, not anonymisation: usernames are public in the CC0 dump. We store no names. Also `played_on` from `UTCDate`: H0b and H2 need the game date, and adding it later would cost another Kaggle run.
3. `ml/src/premove_ml/kaggle_run.py`: no change needed. `fetch_glob` reads the version.
4. `ml/model-cards/dump-positions.md`: v2 section with the band, keys and the expected size (about 3 million games, about 7 GB). Counts follow after the run.
5. HANDOFF.md, `docs/product/design-notes.md`: Phase F on hold (no budget phones), G and H go ahead.
6. Checks, commit, push, PR. After Shrish's OK and merge: `kaggle_run push --job dump` on main.

### H0b: attempts (after H0a merges, while Kaggle runs)
1. Tests first in `ml/tests/test_implicit_attempts.py` on fixture games built by hand: an opponent hangs a knight and the mover takes it (found, hangingPiece). The mover plays elsewhere (missed). A fork with one winning move. No opportunity (drop under 10). A gap under 10 (not puzzle-like, dropped). Engine faked with a dict oracle, as in `coach_facts.DictOracle`.
2. `ml/src/premove_ml/implicit_attempts.py`:
   - `sample_players`: 5,000 player keys, 2,500 per band (800 to 1599, 1600 and up by median mover rating), each with 10 or more games in the month. Pick by md5 of the key, so the sample is fixed.
   - `candidates`: DuckDB query over the v2 shards. Rows of sampled players after an opponent mistake. Prints counts only.
   - Line search with the `think_lines` engine (Node, product build), extended to return the PV. Sharded, resumable, `--limit`, 2 workers, as in `think_lines`.
   - Output `ml/data/attempts/attempts-v1/<month>/`: `game_id`, `ply`, `split`, `player_id`, `band`, `mover_elo`, `theme`, `found`, `gap`, `phase`, `think_s`, timestamp of the game. One row per theme, so a fork-and-pin position gives two rows.
   - `manifest.json` with counts per theme and band. MLflow run (experiment `implicit-attempts`).
3. Laptop slice run on the first v2 shard with `--limit`. Full laptop run once the Kaggle data is fetched (about 500,000 searches, about 3 h at 2 workers).
4. Data card `ml/model-cards/implicit-attempts.md` with attempt counts per theme and band, found rates, limits and Reproduce commands.

## Files to create or change
- H0a: `ml/src/premove_ml/dump_extract.py`, `ml/tests/test_dump_extract.py`, `ml/model-cards/dump-positions.md`, `docs/product/design-notes.md`, `HANDOFF.md`, `docs/process/session-log.md`.
- H0b: `ml/src/premove_ml/implicit_attempts.py`, `ml/src/premove_ml/think_lines.py` (PV return), `ml/tests/test_implicit_attempts.py`, `ml/model-cards/implicit-attempts.md`, `docs/product/ml-plan.md` (H0 row).

## Tests (written first for chess logic)
- H0a: band edges 799, 800, 1599, 1600. Key equality across colours and case. Schema has the two new columns.
- H0b: the five fixture cases above, a multi-theme position, determinism of the player sample, resume skips done shards.

## Done means (each check has a command and its expected result)
- `uv run --package premove-ml pytest ml/tests -q --tb=short -p no:cacheprovider`: all pass.
- `uv run mypy ml/src ml/tests` and `uv run ruff check ml`: clean.
- H0a: `python -m premove_ml.dump_extract --month 2026-10 --limit-games 20000 --workers 2 --no-mlflow` writes `positions-v2` with the new columns. Kaggle kernel status shows running after push.
- H0b: slice run writes attempts and a manifest. The card lists counts per theme and band.

## Docs (what this change updates: docstrings, reference, how-to, ADR, README, glossary)
- Module docstrings, both data cards, design-notes line, ml-plan H0 row, glossary entry for "implicit attempt" in H0b.

## Decisions for Shrish (plain language: options, recommendation, why)
1. One Kaggle run for all players rated 800 and up (recommended), or a separate 800 to 1599 slice. One run gives the same player keys for both bands and keeps mixed games (1500 against 1700). Cost: about 7 GB of shards instead of 2.5 GB. E: has 245 GB free.
2. 5,000 players as 2,500 per band (recommended), or 5,000 per band. Half per band keeps the engine run near 3 laptop hours. H1 can grow it later.
3. Month 2026-10 (recommended): same month as E4, so E5 and E6 numbers stay comparable. H2 adds 2026-11 for its 8 weeks.

## Risks and things out of scope
- Kaggle 12 h limit. Download takes about 7.3 h. Parsing grows about 2.8 times but runs alongside. `--stop-after-s` stays at 39,600 s, so a slow run stops cleanly and resumes.
- Selection bias: only analysed games carry evals. Low-rated players may request analysis less. The card reports the kept share per band.
- Opportunities only after an opponent mistake. Tactics the opponent set up on purpose are not counted. The card says so.
- Out of scope: other themes, learner models (H1), weekly rates (H2).

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- None. Reuses python-chess, DuckDB, pyarrow, the Node engine from `think_lines` and the Kaggle runner.

## Review (self-review, replaces the Cowork review per Shrish on 2026-12-07)
- Verdict: approve with changes
- Required changes:
  - Split into H0a and H0b. H0 alone passes the 400-line limit, and the long Kaggle job should launch first. Done above.
  - H0b must not stack on H0a. It branches from main after H0a merges.
  - Kaggle push happens from main after merge, with Shrish's OK. It runs under his account.
- Notes:
  - Checked against docs/process/review-checklist.md: one task per branch, tests first, no new dependency, no data file read (DuckDB counts only), CLAUDE.md writing rules.
  - Player keys are hashes of public usernames. Tracked files hold counts only, never a key.
