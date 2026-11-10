# Plan: Session E2a, theme features as a sharded, resumable job

- Status: in progress, steps 1 to 14 done. Steps 15 and 16 (Kaggle upload and launch) wait for the kaggle CLI. PRs #48, #49, #50
- Session: E2a (docs/product/phase-e-decisions.md, session plan table and "Order from Oct 27")
- Task: hand-built features for the theme classifier, computed by a sharded, resumable job over all three splits. Tests first. Sample run, then the full run on the laptop overnight
- Branch: `feat/theme-features` (part 1), `feat/theme-features-job` on it (part 2), `feat/kaggle-runner` on that (part 3, addendum)
- Date: 2026-10-27

## Context
- HANDOFF.md is stale. It ends at D1 (PRs #38 to #40). All three are merged (main is at a83ce67, #41).
- E0 and E1 are merged. `ml/data/puzzles/puzzles.parquet` (6,157,341 rows, split v1) and `manifest.json` exist on the laptop.
- E1 rules v1 score macro F1 0.80 on validation. They took 779 s for 616,750 puzzles, about 1.3 ms per puzzle.
- Five doc files on main are uncommitted. They hold the Oct 27 reorder: E2 split into E2a and E2b, long jobs first, the long job rules and decisions 6 to 8.
- Phase E decisions 6 to 8 are accepted as recommended. 6: E2a full run on the laptop overnight. 7: E4 on Kaggle CPU. 8: decide E3 after E2b.
- E2b (LightGBM) reads the shards this session writes. E2a trains nothing.

## Summary of where we stand
- Stopped after D1 and the CI speed fix (#41). No failing tests.
- Open: the C7a phone run for ADR 0012. Uvicorn access log holds the OAuth code (issues log).
- Next step: E2a, the first long job in the Oct 27 order.

## Goal
- `premove_ml.features.puzzle_features(fen, moves)` returns a fixed dict of 53 numbers for one puzzle. `line_features(board, line)` does the same for a position and a line, so the product can pass the engine line later.
- `uv run --package premove-ml python -m premove_ml.theme_features` writes numbered Parquet shards per split, a progress file and, at the end, a manifest. A rerun skips finished shards.
- A sample run (`--limit`) finishes in minutes and gives the rows per second. The full run is launched by Shrish and its progress file updates.

## Board convention (same as E1)
- `FEN` is before the opponent's last move. The job plays `Moves[0]` first. Every feature reads the position after it, with the solver to move.
- "Own" means the solver. "Opp" means the other side. The first solver move is `Moves[1]`. The line is `Moves[1:]`.

## Features v1 (53 columns, all int or float)
Piece values are 1, 3, 3, 5, 9 as in `themes.PIECE_VALUES`. Kings never count toward material.

Position, one column per side (`own_` and `opp_`), 28 columns:
1. `pawns`, `knights`, `bishops`, `rooks`, `queens`: piece counts.
2. `attacked`: non-king pieces attacked by the other side.
3. `undefended_attacked`: of those, the pieces with no defender.
4. `hanging`: knights, bishops, rooks and queens that are attacked, and undefended or attacked by a cheaper piece. Same rule as `themes._is_hanging`.
5. `pinned`: pieces pinned to their own king.
6. `king_zone_attacks`: squares in the king's 3x3 zone attacked by the other side.
7. `king_shield`: own pawns on the three squares in front of the king.
8. `king_escapes`: squares next to the king that are not own pieces and not attacked.
9. `back_rank_weak`: 1 when the king is on its first rank and own pieces fill the rank in front (files next to the king). Same shape as the backRankMate rule.
10. `mobility`: pseudo-legal moves for that side.

Position, 5 more columns: `material_diff` (own minus opp), `phase_material` (non-pawn material of both sides), `own_in_check`, `own_checks` (legal checking moves), `own_captures` (legal captures). So 33 position columns.

First solver move, 14 columns:
- `move_piece` (1 to 6), `move_capture_value` (0 for a quiet move), `move_is_check`, `move_checkers` (checkers after the move), `move_is_promotion`, `move_is_castling`, `move_is_mate`.
- `move_targets`: enemy pieces the moved piece attacks after the move, the king included.
- `move_valuable_targets`: of those, the king, pieces worth more than the mover, or undefended pieces. Same test as the fork rule.
- `move_discovered_targets`: enemy pieces that another own slider now attacks through the vacated square.
- `move_piece_hanging`: the moved piece hangs after the move.
- `opp_pinned_after`, `opp_hanging_after`, `opp_king_escapes_after`: the opp columns again, after the move.

Line, 6 columns: `line_solver_moves`, `line_captures`, `line_checks`, `line_promotions` (solver moves only), `line_ends_in_mate`, `line_material_gain` (`material_diff` at the end minus at the start).

An empty line gives 0 for every move and line column. An illegal move raises `ValueError` with the ply number and no position, like `themes.tag_line`.

## Shard layout, progress file and manifest
- Output folder: `ml/data/features/theme-v1/`. Sample runs go to `ml/data/features/theme-v1-sample/`, so they never mix.
- Shard rule: `shard = int(md5(PuzzleId)[8:16], 16) % n`. It uses the next 8 hex digits, not the split digits, so shards are even inside a split. Python `shard_of` and DuckDB `SHARD_SQL` both exist, and a test checks they agree.
- Shard counts: train 48, validation 6, test 6. Each shard holds about 100,000 puzzles, so a crash loses at most a few minutes.
- File: `<split>/shard-0007.parquet`. Columns: `puzzle_id`, `split`, `rating`, the 53 features, 10 `rule_<theme>` flags from `tag_puzzle` (Decision 2), 10 `label_<theme>` flags from the Lichess `Themes`.
- A worker writes `shard-0007.parquet.part` in row groups of 20,000, then renames it. A finished name means a complete shard. At start the job deletes stale `.part` files.
- Order: validation shards, then test, then train. Small splits finish early.
- `progress.json`, rewritten after each shard (temp file, then `os.replace`): features version, git commit, workers, shards done of 60, rows done of the total, skipped rows, elapsed seconds, rows per second, seconds left, and per shard rows, skipped, seconds and commit. No puzzle id, FEN or move enters it.
- The job refuses to resume when `progress.json` holds another features version. It prints which folder to use and exits 1.
- `manifest.json`, written only when all 60 shards exist: input sha256 and row count from the puzzle manifest, features version, rules version, split rule, shard rule, git commits seen, rows and skipped per split, summed shard seconds, wall time and the column list. The job checks rows plus skipped per split against the input split count. A mismatch exits 1.
- One MLflow run in the `theme-features` experiment at the end, with the manifest numbers.
- `--workers N` (default 2, the laptop's physical cores) runs shards in a `multiprocessing` pool. `--workers 1` runs in the main process. Tests use that.
- `--limit N` keeps the first N puzzles of each shard by md5 of PuzzleId. The same code runs. `--limit 500` gives 30,000 puzzles.

## Steps (in order, with file paths)

Part 1, `feat/theme-features`:
1. `git checkout -b feat/theme-features` from main. The five doc changes come along.
2. Record decisions 6 to 8 as accepted on Oct 27 in `docs/product/phase-e-decisions.md`. Commit the five doc files plus that line: "Docs: Phase E order from Oct 27, E2 split into E2a and E2b, decisions 6 to 8".
3. Tests first: write `ml/tests/test_features.py` (list below). Run it and see it fail.
4. Write `ml/src/premove_ml/features.py`: `FEATURES_VERSION = "v1"`, `FEATURE_COLUMNS`, `line_features`, `puzzle_features`. python-chess only. Run the tests until they pass.
5. `uv run ruff check ml`, `uv run ruff format --check ml`, `uv run mypy ml/src ml/tests`, `uv run pytest ml/tests -q --tb=short`.
6. Time the features on the 20,000 validation sample with a one-off script in the job tmp dir. It prints ms per puzzle only. Record the number in the PR.
7. Docs for part 1: feature list section in `ml/model-cards/theme-classifier.md` and a "Features v1" section in `ml/README.md`.
8. Commit, push, open PR "Session E2a part 1: theme features v1". Confirm CI green.

Part 2, `feat/theme-features-job` on top of part 1:
9. Tests first: write `ml/tests/test_theme_features.py` (list below). See it fail.
10. Write `ml/src/premove_ml/theme_features.py`: `SHARDS`, `shard_of`, `SHARD_SQL`, `run(...)`, `main(argv)`. Reuse `paths.DATA_DIR`, `split.SPLIT_SQL` and `Split`, `themes.tag_puzzle`, `themes.THEMES`, `tracking.git_commit` and `tracking.start_run`. Shard, progress and manifest code stays in this module. E4 can lift it out when it needs it.
11. Add `pyarrow` as a direct dependency of `ml/pyproject.toml` (see the dependency section). `uv lock` must show no new package. If mypy finds no types for pyarrow, add an `ignore_missing_imports` override in the root `pyproject.toml`, like asyncpg.
12. Same lint, type and test commands as step 5.
13. Sample run: `uv run --package premove-ml python -m premove_ml.theme_features --limit 500`. Record the wall time, rows per second and the estimated full run time from `progress.json`. Rerun the same command: it must skip all 60 shards. Delete one sample shard and rerun: it must redo only that one.
14. Docs for part 2 (see Docs). Commit, push, open PR "Session E2a part 2: sharded theme feature job". Confirm CI green.
15. Launch (Decision 3). Shrish opens his own PowerShell window in the repo on `feat/theme-features-job`, sets sleep to never on power, and runs:
    `uv run --package premove-ml python -m premove_ml.theme_features *> ml/data/features/theme-v1.log`
16. Claude Code reads `ml/data/features/theme-v1/progress.json` twice, a few minutes apart, and checks that shards done and rows done grow. It prints counts only.
17. Add a dated "E2a launched" line with the sample numbers to `docs/product/phase-e-decisions.md` in the handoff commit. Run /handoff on `feat/theme-features-job`. /handoff comes before merge review.

## Files to create or change
- Create: `ml/src/premove_ml/features.py`, `ml/src/premove_ml/theme_features.py`, `ml/tests/test_features.py`, `ml/tests/test_theme_features.py`.
- Change: `ml/pyproject.toml` (pyarrow), `uv.lock` (direct dependency entry only), root `pyproject.toml` (mypy override, only if needed).
- Docs: `ml/README.md`, `ml/model-cards/theme-classifier.md`, `ARCHITECTURE.md` (ml row), `docs/reference/glossary.md`, `docs/product/phase-e-decisions.md`, the five doc files already modified on main, HANDOFF.md (by /handoff).

## Tests (written first for chess logic)
`ml/tests/test_features.py`, hand-built FENs with both kings, reusing positions from `test_themes.py`:
- Back-rank position `6k1/5ppp/8/8/8/8/5PPP/R5K1 w`, line `a1a8`: `opp_back_rank_weak` 1, `opp_king_shield` 3, `opp_king_escapes` 2, `move_is_mate` 1, `line_ends_in_mate` 1.
- Knight fork `r3k3/8/8/1N6/8/8/8/4K3 w`, line `b5c7 e8e7 c7a8`: `move_is_check` 1, `move_targets` 2, `move_valuable_targets` 2, `line_material_gain` 5, `line_captures` 1.
- Bishop pin `4k3/7p/2n5/8/8/8/8/4KB2 w`, `f1b5`: `opp_pinned` 0, `opp_pinned_after` 1.
- Discovered attack `g2h4` with the h1 bishop: `move_discovered_targets` 1. With the f3 pawn blocking: 0.
- Double check `e4f6`: `move_checkers` 2.
- Rook ladder mate in 2: `line_solver_moves` 2, `line_checks` 1.
- Hanging rook from `test_theme_eval.py` (`h5d5 c3d5` as a puzzle): solver is Black, `opp_hanging` 1, `move_capture_value` 5.
- Material counts and `material_diff` on the start position after `e2e4 e7e5`.
- Mirror check: `board.mirror()` with the mirrored line gives the same features. This catches own and opp mix-ups.
- `FEATURE_COLUMNS` equals the dict keys in order. Every value is int or float. The input board is unchanged.
- An empty line gives 0 for all move and line columns. An illegal move and an invalid FEN raise `ValueError` without the position in the message.

`ml/tests/test_theme_features.py`, a synthetic Parquet like `test_theme_eval.py` (about 20 rows over three splits, one illegal row), small shard counts passed in, `workers=1`:
- `shard_of` and `SHARD_SQL` agree on 1,000 generated ids.
- A run writes shards under each split. Rows plus skipped per split equal the input. Columns equal metadata, features, rule flags and labels. Label and rule flags match by hand for two rows.
- A rerun leaves every shard file untouched (same `st_mtime_ns`).
- A stale `.part` file is deleted. A deleted shard is redone, the others are not.
- `progress.json` from another features version stops the run with exit 1.
- `progress.json` and `manifest.json` contain no puzzle id, FEN or move string from the input.
- `--limit 1` caps each shard at one row and writes to the sample folder.
- The manifest holds the input sha256, rows per split and the commit. One MLflow run in a temp store.

## Done means (each check has a command and its expected result)
- `uv run pytest ml/tests -q --tb=short`: all pass, the new tests included.
- `uv run mypy ml/src ml/tests`: no errors. `uv run ruff check ml` and `uv run ruff format --check ml`: clean.
- `uv lock --check`: passes. The lock diff adds pyarrow to the premove-ml dependencies only.
- Sample run `--limit 500`: 60 shards, 30,000 rows minus skipped, wall time and rows per second recorded in the model card and the PR.
- Second sample run: "60 of 60 shards already done" and no file changes.
- Full run: `progress.json` shows shards done and rows done growing between two reads.
- CI green on both PRs.

## Docs (what this change updates: docstrings, reference, how-to, ADR, README, glossary)
- Docstrings on every public function, Google style (ruff D rules).
- `ml/README.md`: "Build the theme features" section. Commands for sample and full runs, the folder layout, how to resume, how to read `progress.json`, the sleep setting, and that the test split shards are read only by E2b's final score.
- `ml/model-cards/theme-classifier.md`: the feature list and the sample timing. E2b fills in the model rows.
- `ARCHITECTURE.md`: add `features.py` (`puzzle_features`) and `theme_features.py` (`main`) to the `ml/` row.
- `docs/reference/glossary.md`: "Feature shard" and "Progress file".
- `docs/product/phase-e-decisions.md`: decisions 6 to 8 accepted on Oct 27, and the E2a launch line.
- No ADR. No new service or design choice beyond the Phase E decisions.

## Decisions for Shrish
1. Split the work into two stacked PRs. Part 1 is the feature code and its tests, about 450 lines. Part 2 is the job, its tests and docs, about 450 lines. One PR would be about 900 lines, over the 400 line guide. Recommended: two PRs, like E1 and D1.
2. Store the 10 rule flags next to the features. A: yes (recommended). E2b can then report LightGBM on features alone and on features plus rules, and the cost is about 1.3 ms per puzzle, under an hour of the run. B: no. E2b reruns the rules itself if it wants them.
3. Who starts the full run. A: Shrish, in his own PowerShell window (recommended). The run outlives this Claude Code session and /clear, and Phase E says the full run is launched by hand. B: Claude Code starts it in the background. It may stop when the session ends.
4. Which branch the full run runs from. A: `feat/theme-features-job` as pushed (recommended). The manifest records that commit. Workers load the code once, so later branch switches in the same folder do not change a running job. A resume after a crash uses whatever is checked out, so resume only from the same branch. B: wait for both merges, then run from main. Costs a day.

## Risks and things out of scope
- Run time. Rules cost 1.3 ms per puzzle. Features add maybe 1 to 3 ms. Over 6.16M puzzles on 2 workers that is about 3 to 6 hours. The sample run gives the real estimate before launch. If it says over 10 hours, I drop to fewer shards per night and report that, not change the features.
- Memory: each worker holds at most one 20,000 row group. Two workers stay well under 1 GB.
- Windows sleep or an update reboot stops the run. Shards and resume make the loss one shard per worker.
- The test split shards are computed but not read in this session. Only E2b's final score reads them.
- Features duplicate a small part of `themes.py` (the hanging test). E2b moves both to `premove_chess.board_tags` with a rules version bump. Not here.
- Out of scope: LightGBM, the hand-labeled 100 positions, any `themes.py` change, E4 and Kaggle, a shared sharding library.
- Claude Code never prints feature rows or puzzle rows. Only counts, timings and schemas.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- `pyarrow` as a direct dependency of `ml/` (Apache-2.0). It is already in `uv.lock` at 25.0.1 through mlflow, so nothing new is downloaded. The job needs a Parquet writer that writes row groups from Python columns. DuckDB has no fast path for that without pyarrow or pandas. Declaring it stops the job from breaking if mlflow drops it.
- No new service. No new top-level folder. `ml/data/features/` is gitignored under `data/`.

## Review (Cowork, 2026-10-27)

Verdict: approved with changes. The feature set is concrete and testable, the mirror test is a good guard against own and opp mix-ups, and the job rules match the Oct 27 long job rules. The changes below make the overnight run safe while other sessions use the same folder.

### Required changes
1. Run the full job from its own git worktree. D2 and D3 will switch branches and run `uv sync` in the main folder while the job runs. On Windows, `uv sync` can fail on files a running job holds, or change packages under it. So step 15 becomes: `git worktree add ..\PremoveChess-e2a feat/theme-features-job`, then in that folder `uv sync --package premove-ml` and run the job with `--data-dir E:\Projects\PremoveChess\ml\data`, so it reads the existing puzzle Parquet and writes shards next to it. `ml/README.md` gives these commands. The worktree is removed after E2b reads the shards (`git worktree remove`).
2. Enforce the resume rule in code. On resume, if the current git commit differs from the commit in `progress.json`, or `ml/src` has uncommitted changes, exit 1 with a clear message. A flag `--allow-commit-change` overrides it and records both commits. Decision 4 then holds without anyone remembering it. Test both cases.
3. A lock file. The job writes `job.lock` with its PID in the output folder and refuses to start if the lock exists and that PID is alive. A stale lock (dead PID) is replaced. This stops two runs from deleting each other's `.part` files. Test the stale case.
4. Metadata is not a feature. `puzzle_id`, `split`, `rating` and the `label_` columns are metadata. The product never knows a puzzle rating. Name the feature columns in the manifest (already planned) and add one sentence to `ml/README.md` and the model card: E2b trains only on `FEATURE_COLUMNS`, optionally plus the `rule_` flags (Decision 2).
5. No worker recycling. Do not set `maxtasksperchild` on the pool. A recycled worker would import whatever code is on disk at that moment. State this in a comment, with the reason.
6. Line length note for E2b and E8. Puzzle lines are short and forcing. The product will pass an engine line, which can be long. Add one line to the model card Limits: the product must cut the engine line to the same shape (for example, solver moves until the line stops forcing, at most 4) before calling `line_features`. E2b or E8 picks the rule.

### Decisions (all accepted as recommended)
1. Two stacked PRs.
2. Store the 10 rule flags next to the features.
3. Shrish starts the full run in his own PowerShell window, from the worktree (required change 1).
4. Run from `feat/theme-features-job` as pushed. Resume only from the same commit (required change 2).

### Notes for Shrish, no action for Claude Code
- Before the launch: plugged in, sleep set to never on power, and pause Windows updates for a week (Settings, Windows Update). An update reboot is the most likely overnight failure.
- Close the lid only if "lid close on power" is set to do nothing. Otherwise keep it open.

## Review addendum (Cowork, 2026-10-28)

Shrish's laptop has a faulty system SSD and 8 GB RAM. It crashes under memory pressure. The full feature run moves to Kaggle (Phase E decision 6 changed to B, see `docs/product/phase-e-decisions.md` and the new "Dev machine limits" in CLAUDE.md). This replaces required change 1 and Decisions 3 and 4 above. Required changes 2 to 6 stay.

### Changes
1. Part 3, `feat/kaggle-runner`, stacked on part 2. E4 reuses it.
   - `ml/kaggle/`: a kernel template (script kernel, CPU, internet on for `pip install`) and `premove_ml.kaggle_run`, a small CLI that: builds the `premove-ml` wheel with `uv build --package premove-ml`, uploads it as a new version of a private dataset `premove-ml-code`, writes `kernel-metadata.json` with the code and data datasets attached, and runs `kaggle kernels push`. Subcommands `status` and `fetch` wrap `kaggle kernels status` and `kaggle kernels output`, then place shards under `ml/data/features/theme-v1/`.
   - The kernel installs the wheel and `chess`, runs `theme_features --workers 4 --no-mlflow` (add that flag), and writes shards to `/kaggle/working/`. MLflow logs on the laptop after `fetch`, from the manifest.
   - The puzzle data: a one-time `kaggle datasets create` of the laptop's `ml/data/puzzles/` folder (Parquet plus manifest) as a private dataset `premove-puzzles-v1`. The job checks the manifest sha256 matches before it starts.
   - The Kaggle token stays in `C:\Users\DELL\.kaggle\kaggle.json`. Claude Code never reads it. Every command uses the `kaggle` CLI.
   - Tests: the CLI builds a correct `kernel-metadata.json` and command lines with the `kaggle` calls mocked. No network in tests.
   - Resume on Kaggle: a 12 hour session ends the kernel. `fetch` keeps finished shards. A second push with the shards attached as input continues. Document it, do not build it unless the sample timing says the run passes 10 hours.
2. Laptop runs: only `--limit` samples, `--workers 2` at most. Step 13 stays. Steps 15 and 16 become: Shrish completes the Kaggle setup, Claude Code runs `premove_ml.kaggle_run push`, then `status` a few minutes later and reports counts only.
3. Local checks: unit tests and lint for `ml/` only. No Docker is needed this session, so Docker stays off. Shrish quits the Claude desktop app while Claude Code runs.
4. Size: part 3 should stay near 300 lines. If it grows past 500, stop and report.

### Decisions (accepted)
- Kaggle for the full run. The upload of the 300 MB Parquet happens once, from the healthy HDD.
- The wheel as the code bundle. It pins the exact commit that ran, and the manifest records it.

## Applied review (Claude Code, 2026-11-10)
- Required change 1 and Decisions 3 and 4 are replaced by the addendum. No worktree. The full run goes to Kaggle.
- Change 2: `theme_features` stores the code commit in `progress.json`. A resume exits 1 on another commit or uncommitted `ml/src` changes. `--allow-commit-change` overrides and records both.
- Change 3: `job.lock` with the PID. A live PID stops the run. A dead PID lock is replaced.
- Change 4: README and model card say E2b trains on `FEATURE_COLUMNS` and optionally the `rule_` flags only.
- Change 5: the pool sets no `maxtasksperchild`. A comment gives the reason.
- Change 6: model card Limits line on cutting the engine line.
- Addendum: part 3 `feat/kaggle-runner` with `ml/kaggle/kernel.py` and `premove_ml.kaggle_run` (`data`, `push`, `status`, `fetch`). The job gains `--puzzles`, `--out-dir`, `--commit`, `--expect-sha256` and `--no-mlflow`.
- Kaggle auth is the new-style token file `~/.kaggle/access_token.txt`. It needs Kaggle CLI 1.8.0 or later. Claude Code never reads the token.
- Steps 15 and 16 become: `kaggle_run data` once, `kaggle_run push`, then `kaggle_run status`. If the CLI is missing, the session stops before the upload and lists the setup.
