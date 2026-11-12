# Plan: Session E2b, LightGBM theme classifier

- Status: in progress (Cowork review applied 2026-11-12)
- Session: E2b
- Task: LightGBM, one model per pattern theme, on the E2a features. Rules switch to `premove_chess.board_tags` (rules v2). Test split scores and a 100-position hand-labeled check in the model card.
- Branch: `feat/theme-lgbm` (part 1), `feat/theme-lgbm-train` (part 2, base part 1), `feat/theme-lgbm-check` (part 3, base part 2)
- Date: 2026-11-11

## Context
- E2a wrote 53 features plus 10 rule flags and 10 labels for all 6,157,341 puzzles to `ml/data/features/theme-v1/` (60 shards, 194 MB, 0 skipped). Row counts checked with DuckDB: train 4,925,976, validation 616,750, test 614,615.
- Rules v1 score macro F1 0.80 on validation (E1). Weak themes: pin 0.44, hangingPiece 0.58, fork 0.73.
- `themes.py` still holds a copy of `hangingPieces`. Phase E's E2b row says to use `premove_chess.board_tags` with a rules version bump.
- The product labels the position before a user's mistake. Puzzles start after the opponent's mistake. The hand-labeled check measures that gap.
- No Docker. Everything runs on the laptop with `uv`. Peak memory stays under about 1 GB (decision 1).
- Over 400 lines in total, so three stacked PRs, as in E4.

## Goal
- Train LightGBM for the 7 pattern themes: backRankMate, discoveredAttack, fork, pin, skewer, hangingPiece, trappedPiece.
- Headline: macro F1 on those 7, LightGBM vs rules, on the test split. Also a 10-theme row, with the rules filling mateIn1, mateIn2 and doubleCheck.
- Rules v2 use `premove_chess.hanging_pieces`. Same output as v1, proven on the full validation split.
- Hand-labeled check on 100 positions before `thibault`'s errors in the fixture games, rules vs LightGBM.

## Steps (in order, with file paths)

### Part 1: rules v2 (`feat/theme-lgbm`, about 80 lines)
1. `ml/pyproject.toml`: add `premove-chess` (workspace member). `uv sync`.
2. `ml/src/premove_ml/themes.py`: delete `_hanging_pieces`. Call `premove_chess.hanging_pieces(board.fen(), color)` and map square names back with `chess.parse_square`. `_is_hanging` stays: `_lands_hanging` needs one square, and `board_tags` has no single-square function. `RULES_VERSION = "v2"`. Update the module docstring.
3. `ml/tests/test_themes.py`: run first, unchanged. Add one test that rules v2 match a fixed set of `hangingPiece` and `trappedPiece` cases from the existing test positions. All existing tests must pass with no edits.
4. Kaggle runner. The kernel installs the `premove-ml` wheel with `--no-deps`, so `import premove_chess` would fail on Kaggle. `ml/src/premove_ml/kaggle_run.py` builds both wheels. `job.json` gets `wheels` (a list) in place of `wheel`. `ml/kaggle/kernel.py` installs each. `ml/tests/test_kaggle_run.py` asserts both wheels are listed.
5. Parity run: `uv run --package premove-ml python -m premove_ml.theme_eval --split validation`. About 13 minutes. Compare tp, fp and fn per theme with the E1 report `ml/data/eval/theme-rules-validation.json`. Expected: identical. Save the E1 report first as `theme-rules-validation-v1.json`, since the run overwrites it.
6. Commit, push, open PR 1.

### Part 2: LightGBM training and validation scores (`feat/theme-lgbm-train`, about 300 lines)
7. Tests first: `ml/tests/test_theme_lgbm.py` on tiny synthetic shards in `tmp_path` (about 400 rows, a label that copies one feature):
   - `load_split` returns float32 features in a fixed column order, labels per theme, and the row cap by md5 order.
   - `best_threshold` picks the F1-best cut on a hand-built array (worked example in the test).
   - The loader reads `FEATURE_COLUMNS` and the `rule_` flags by name and nothing else. A synthetic shard where `rating` and a `label_` column predict the label perfectly proves both are ignored (review change 2).
   - `train` with 5 rounds and 1 thread saves one model file per theme and `model.json` with thresholds.
   - Two tiny runs with the same inputs give the same thresholds and model text (review change 4).
   - `score --split test` refuses without `--final`.
   - Scores reuse `Counts` and `macro_f1` from `theme_eval`.
8. `ml/src/premove_ml/theme_lgbm.py`, two commands:
   - `train`: reads train (capped at `--train-rows`, default 2,000,000, decision 1) and validation, shard by shard, into float32 numpy arrays. Features: the 53 columns plus the 10 rule flags (decision 2). `move_piece` is categorical. Builds one LightGBM `Dataset`, then swaps the label per theme. Fixed parameters: 63 leaves, learning rate 0.1, at most 500 rounds, early stop after 30 rounds on validation log loss, 2 threads, `seed=0`, `deterministic=True`, `force_col_wise=True` (review change 4). Picks a threshold per theme on validation. Writes `ml/data/models/theme-lgbm-v1/<theme>.txt` and `model.json` (versions, LightGBM version, thresholds, rounds, feature list, train rows). MLflow logs the LightGBM version too. Writes `ml/data/eval/theme-lgbm-validation.json`. Logs one MLflow run (experiment `theme-lgbm`) with params, metrics and the model files.
   - `score --split validation|test`: loads the models, scores one split, writes `theme-lgbm-<split>.json` with 7-theme and 10-theme macro F1 and micro F1. The 10-theme row takes mateIn1, mateIn2 and doubleCheck from the rule flags. `--split test` needs `--final`.
   - Prints counts and F1 tables only. Never a row.
9. `ml/pyproject.toml`: add `lightgbm` and `numpy`. Root `pyproject.toml`: mypy override for `lightgbm` if its hints fail strict mode.
10. Train run: `uv run --package premove-ml python -m premove_ml.theme_lgbm train`. Check free RAM first (`Get-CimInstance Win32_OperatingSystem`). Expected: under 30 minutes, under 1 GB for the process.
11. `ml/model-cards/theme-classifier.md`: validation table, LightGBM vs rules per theme. Commit, push, open PR 2.

### Part 3: test score and hand-labeled check (`feat/theme-lgbm-check`, about 250 lines)
12. Tests first: `ml/tests/test_hand_check.py`:
   - SAN variation to UCI line, cut at 4 solver moves (decision 3). Synthetic FENs with both kings.
   - Candidate pick from a tiny synthetic game JSON: only the user's judged moves with a variation, fixed md5 order, at most N.
   - Scoring from a small labels CSV: rules and LightGBM counts per theme, plus the false-positive rate on rows labeled `none` (review change 1).
   - The candidate pick keeps positions whose best line is quiet (no capture or check).
   - The `changed` count compares `draft_labels` with `labels` (review change 3).
   - No network in tests.
13. `ml/src/premove_ml/hand_check.py`, two commands:
   - `sheet`: reads the 50 game ids in `packages/chess-core/fixtures/lichess-50.summary.json`. Fetches them once with `POST /api/games/export/_ids` (JSON, `evals=true`, a browser user agent) to `ml/data/hand-check/games.ndjson`. The committed fixture dropped `best` and `variation`, so this fetch restores the Lichess best line. Picks 100 positions before `thibault`'s judged moves: blunders and mistakes first, then inaccuracies. No filter on how the best line looks: quiet lines stay in. Writes `ml/experiments/theme-lgbm/hand-labels.csv`: game id, ply, judgment, FEN, best line in UCI, Lichess URL, `draft_labels`, `draft_reason`, empty `labels`, empty `changed`, `note`. A label is a space-separated list of themes or the word `none`.
   - `score`: reads the labeled CSV. Refuses rows with empty `labels`. Runs `tag_line` and the LightGBM models (`line_features` plus rule flags) on the cut line. Writes `ml/data/eval/theme-hand-check.json`. Prints per-theme agreement counts, the false-positive rate per method on `none` rows, and how many rows Shrish changed.
14. Labeling (decision 4, review change 3). Claude Code fills `draft_labels` and `draft_reason` before any model runs. Shrish opens each Lichess URL and writes the final value in `labels`, and `yes` in `changed` where he disagreed. More than 30 changed rows means the drafts are unreliable, and the card says so. Commit the labeled CSV.
15. Final test numbers, run once:
   - `uv run --package premove-ml python -m premove_ml.theme_eval --split test` (rules v2, about 13 minutes).
   - `uv run --package premove-ml python -m premove_ml.theme_lgbm score --split test --final`.
16. Docs (below). Commit, push, open PR 3. Confirm CI green on all three PRs. Run /handoff.

## Files to create or change
- Part 1: `ml/pyproject.toml`, `ml/src/premove_ml/themes.py`, `ml/tests/test_themes.py`, `ml/src/premove_ml/kaggle_run.py`, `ml/kaggle/kernel.py`, `ml/tests/test_kaggle_run.py`, `uv.lock`
- Part 2: `ml/src/premove_ml/theme_lgbm.py` (new), `ml/tests/test_theme_lgbm.py` (new), `ml/pyproject.toml`, `pyproject.toml` (mypy override only if needed), `uv.lock`, `ml/model-cards/theme-classifier.md`
- Part 3: `ml/src/premove_ml/hand_check.py` (new), `ml/tests/test_hand_check.py` (new), `ml/experiments/theme-lgbm/README.md` (new), `ml/experiments/theme-lgbm/hand-labels.csv` (new, about 15 KB, public game ids and FENs), `ml/model-cards/theme-classifier.md`, `ml/README.md`, `docs/product/phase-e-decisions.md`, `HANDOFF.md`

## Tests (written first for chess logic)
- `test_themes.py`: all existing cases pass on rules v2 with no edits, plus the v2 parity cases.
- `test_theme_lgbm.py`: loader, threshold pick, train on tiny shards, test-split guard, reuse of `Counts`.
- `test_hand_check.py`: SAN to UCI, line cut, candidate pick, scoring from CSV.
- `test_kaggle_run.py`: both wheels in `job.json`.
- Command: `uv run pytest ml/tests -q --tb=short`. Lint: `uv run ruff check ml`, `uv run ruff format --check ml`, `uv run mypy ml/src ml/tests`.

## Done means (each check has a command and its expected result)
- `uv run pytest ml/tests -q --tb=short`: all pass (137 plus the new ones).
- `uv run mypy ml/src ml/tests` and `uv run ruff check ml`: clean.
- Parity: `theme_eval --split validation` with rules v2 gives the same tp, fp and fn per theme as `theme-rules-validation-v1.json`.
- `theme_lgbm train` finishes and writes 7 model files and `model.json`. MLflow run id recorded in the card.
- `theme_lgbm score --split test --final` and `theme_eval --split test` both ran once. The card's test table holds both rows: 7-theme macro F1 (headline), 10-theme macro and micro F1.
- `hand_check score` ran on 100 labeled rows. The card records rules and LightGBM agreement per theme.
- CI green on PRs 1, 2 and 3.

## Docs (what this change updates: docstrings, reference, how-to, ADR, README, glossary)
- Docstrings on every public function in `theme_lgbm.py` and `hand_check.py`.
- `ml/model-cards/theme-classifier.md`: rules v2 note, LightGBM setup, validation and test tables, hand-labeled check, reproduce commands, limits. Status moves from draft to done for E2. One sentence with the numbers states the E3 call: E3 runs if LightGBM is under F1 0.80 on most of the 7 pattern themes on the test split (review change 5). Limits names the training gap: the model never saw a quiet position (review change 1).
- `ml/experiments/theme-lgbm/README.md`: the commands in order and how the labels were made.
- `ml/README.md`: layout row for `experiments/`, the new commands.
- `docs/product/phase-e-decisions.md`: one "E2b done" line that repeats the E3 call.

## Decisions for Shrish (plain language: options, recommendation, why)
1. How much train data on the laptop.
   - A: a fixed 2,000,000-row sample of train, by md5 order (recommended). About 0.5 GB in memory, about 20 to 30 minutes for 7 models. Rare themes still have over 20,000 positives.
   - B: all 4,925,976 rows. About 1.3 GB plus LightGBM's copy, about an hour. Risky with 8 GB RAM and the faulty SSD.
   - C: all rows on Kaggle CPU. Needs a new job type in the runner, which grows this session.
   - Why A: the laptop limits come first. If validation F1 still climbs at 2M, a later session can run B or C.
2. Rule flags as features.
   - A: the 53 features plus the 10 rule flags (recommended). The product computes the rules anyway, so the flags cost nothing at serving time. Usually a clear F1 gain.
   - B: the 53 features only. A cleaner comparison with the rules, likely lower F1.
3. Line cut for user positions (the open point in the model card).
   - A: keep at most 4 solver moves of the best line (recommended). Puzzle lines are that short. Simple and testable.
   - B: cut when the line stops forcing (no check, capture or threat). Closer to puzzles, but needs its own rule and tests.
4. Who labels the 100 positions.
   - A: Claude Code drafts labels with a one-line reason per row, before any model runs. Shrish checks and fixes every row, about 30 minutes (recommended).
   - B: Shrish labels all 100 alone. More independent, about 1.5 hours.
5. Models for mateIn1, mateIn2 and doubleCheck.
   - A: no models. The rules score 1.00 by definition and fill those three in the 10-theme row (recommended).
   - B: train all 10. Adds about 40 percent run time for no gain.

## Risks and things out of scope
- `premove_chess.hanging_pieces` takes a FEN, so each call re-parses the board. Rules get slower. The parity run reports the time next to E1's 779 s.
- Out of scope: features v2. `features.py` keeps its own `_hangs`. Changing it would need a new 78-minute Kaggle run.
- Out of scope: tuning search, the CNN (E3), ONNX export and serving (E8).
- 100 hand-labeled positions from one player give rough per-theme numbers. Several themes may have under 5 positives. The card says so.
- The Lichess `variation` exists only for judged moves with Lichess analysis. If fewer than 100 qualify across the 50 games, the sheet takes all and the card records the count.
- The test split is read only in step 15, once per method.
- `set_label` on a built LightGBM `Dataset` may be refused. The fallback builds one `Dataset` per theme, about 20 s more each.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- `lightgbm` (MIT). The model this session trains. Already named for `ml/` in `phase-e-decisions.md`. Brings `scipy` (BSD).
- `numpy` (BSD). Feature arrays for LightGBM. Already installed as a LightGBM dependency, listed because the code imports it.
- `premove-chess` (workspace member, no new package). Shared `hanging_pieces`, as the E2b row asks.
- `ml/experiments/` (inside `ml/`, not top-level). The layout in `phase-e-decisions.md` already names it.
- No new service. One Lichess API call fetches 50 public games once.

## Review (Cowork, 2026-11-12)

Verdict: approved with changes. Good catches in the plan: the Kaggle wheel gap once `themes.py` imports `premove_chess`, the parity run before the version bump, the test-split guard, and the 7-theme headline. The changes below are about the gap between puzzles and real user positions, which is where this model will be judged.

### Required changes
1. Quiet positions in the hand check. Every puzzle has a tactic. Most user mistakes do not. A model trained only on puzzles has never seen a quiet position, so it may fire themes where there are none. The labeling sheet must allow "none" as a label, and the candidate pick must not filter out positions whose best line looks quiet. `hand_check score` reports, per method, the false-positive rate on rows labeled "none", next to the per-theme agreement. The card's Limits section names the training gap.
2. Features only from the allowed columns. `load_split` reads `FEATURE_COLUMNS` plus the `rule_` flags by name and nothing else. A test builds a synthetic shard where `rating` and a `label_` column would predict the label perfectly, and checks the loader ignores both.
3. Label drafts (Decision 4, option A, with conditions). Claude Code's drafts and reasons go in a separate column, `draft_labels`. Shrish writes the final value in `labels` after looking at each position on Lichess (the URL column). A `changed` column marks rows where he disagreed. The card reports how many he changed. If he changes more than 30, treat the drafts as unreliable and say so.
4. Reproducible training. Set `deterministic=True`, `force_col_wise=True` and `seed=0`, and record the LightGBM version in `model.json` and MLflow. A rerun with the same inputs must give the same thresholds. One test checks two tiny runs match.
5. The E3 call. The card states the decision 4 outcome in one sentence with the numbers: E3 runs if LightGBM is under F1 0.80 on most of the 7 pattern themes on the test split. The phase doc's E2b line repeats it.

### Decisions (all accepted as recommended, with change 3 on decision 4)
1. A: a 2,000,000-row train sample on the laptop.
2. A: features plus rule flags.
3. A: cut the line at 4 solver moves.
4. A: Claude Code drafts, Shrish checks every row (required change 3).
5. A: no models for the three themes that are true by definition.

### Notes, no action
- No Docker. Check free RAM before the train run, as planned. Quit the Claude desktop app during the train run if free RAM is under 2 GB.
- Thresholds come from validation, which also drives early stopping. Validation numbers are therefore slightly optimistic. The test numbers are the honest ones, as the plan already says.
