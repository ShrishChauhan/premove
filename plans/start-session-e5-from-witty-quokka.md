# Plan: Session E5, expected think time

- Status: done (steps 1 to 12 finished, PRs #58 and #59)
- Session: E5
- Task: think-time model vs the eval-gap heuristic (phase-e-decisions.md, row E5)
- Branch: `feat/think-time` (part 1), `feat/think-time-model` (part 2, based on part 1)
- Date: 2026-11-12

## Context
- HANDOFF: E2b done. PRs #55 to #57 are merged (main is at 496b858). Next step is E5 on the E4 dump shards.
- Row E5: baseline is the eval-gap heuristic (C5 criticality). Model is LightGBM on the `ml-plan.md` features. Metric is MAE on log seconds, plus calibration by phase. Done means a model card with model vs heuristic on the test split.
- Gap: the dump has only the Lichess eval before and after the played move. It has no second-best line. Criticality needs the gap between the two best lines (`premove_chess.criticality`). So neither the baseline nor the "eval gap" feature exists in the data.
- Fix: run the product's own line search on a fixed sample of dump rows. ADR 0012 (C7a) defines it: 10,000 nodes, MultiPV 2, before the move, on Lichess-eval moves. Same engine build as the product: `stockfish-19-lite-single.js` from the pinned `stockfish` npm package, run in Node. The model then sees the same inputs the product has at serve time.
- No Docker. Never load all 85M rows. DuckDB with a 512 MB cap, top-N sampling, streaming reads.

## Goal
- A fixed, reproducible sample of dump positions with engine lines and features (part 1).
- The heuristic and a LightGBM model, scored on the test split by MAE on log1p seconds and calibration by phase (part 2).
- Model card `ml/model-cards/think-time.md` with both methods and the reproduce command.

## Steps (in order, with file paths)

### Part 1: `feat/think-time` (sample and line search job)
1. Check the dump's ply numbering with one DuckDB count (`min(ply)`, rows per ply 1 and 2). The card says ply 1 has no eval before, so plies look 1-based. Each side's first move has no increment. Drop those two plies.
2. Tests first: `ml/tests/test_think_lines.py` (list under Tests).
3. `ml/src/premove_ml/features.py`: add public `position_features(fen) -> dict[str, int]`, a thin wrapper over `_position`. No change to theme features v1 output.
4. `ml/src/premove_ml/think_lines.py`, a sharded, resumable job like `dump_extract`:
   - `sample_keys(dump_dir, split, n)`: DuckDB, 512 MB, 2 threads. Rows with ply 3 or more, `ORDER BY md5(game_id || ':' || ply) LIMIT n`. A second query joins the previous ply (`game_id`, `ply - 1`) for its `fen_before` and `uci`. Returns the selected columns only. The sample never changes for a given n.
   - `engine_lines(fen, analyse)`: MultiPV 2 at 10,000 nodes, hash cleared per position, Threads 1, Hash 16. Converts python-chess scores to `premove_chess` `Cp`/`Mate` from White's view, as `list[Line]`. `analyse` is injectable, so tests use a fake.
   - `row_features(row, lines)`: legal move count, `criticality(fen, lines)`, then `split_obvious` with the previous move (capture flag from the previous `fen_before` and `uci`). Gap in win-chance points with `mover_drop`. Mover's win chance from the best line. Plus `position_features`. Mate lines use the existing `Mate` handling in `win_chance`.
   - Shards of 5,000 rows per split, numbered. A rerun skips shards that exist. Progress file (counts, elapsed, time left). Manifest at the end: dump manifest sha256, engine file sha256, `stockfish` npm version from `package-lock.json` (review change 5), node version, nodes, MultiPV, sample sizes, git commit, run time. MLflow run in experiment `think-lines`.
   - Engine command: `node <repo>/node_modules/stockfish/bin/stockfish-19-lite-single.js` through `chess.engine.SimpleEngine.popen_uci`. One engine per worker. `--workers` default 2.
   - CLI: `--limit` (rows per split for the sample run), `--train`, `--validation`, `--test` sizes, `--workers`, `--engine`.
5. Sample run: `--limit 1000 --workers 2`. Report ms per search and Node memory per worker (review change 3). Check criticality class shares look sane (counts only, no rows).
6. Full run: Claude Code prints the exact command. Shrish runs it in his own PowerShell window, desktop app quit, laptop plugged in, sleep off (review change 2). Train 200,000, validation 25,000, test 50,000 (decision 2). If the sample rate puts 2 workers over 2 h, cut train only and state the size. Claude Code then checks `progress.json`.
7. Commit, push `feat/think-time`, open PR (part 1). Confirm CI green.

### Part 2: `feat/think-time-model` (based on part 1)
8. Tests first: `ml/tests/test_think_time.py`.
9. `ml/src/premove_ml/think_time.py`:
   - `load_split(lines_dir, split)`: reads the part 1 shards into float32 arrays. Target `log1p(think_s)`.
   - Feature columns: clock (`clock_before_s`, `opp_clock_s`, `base_s`, `inc_s`, budget `(base + 40 inc) / 40`, clock over budget, `ply`), ratings (`mover_elo`, `opp_elo`), `phase`, `speed`, `pieces`, line features (gap, best win chance, legal moves, criticality class, previous move capture), and `position_features`. Never `think_s`, `clock_after_s`, `eval_before_cp`, `eval_before_mate`, `eval_after_cp`, `eval_after_mate`, `uci`, `result`, `termination`. They describe the played move or the outcome, or exist only for players who analyse their games (review change 1). The best-line win chance replaces the Lichess evals.
   - Heuristic baseline: class = criticality after `split_obvious` (forced, obvious, critical, normal, flexible). On train, fit one multiplier per class: median of `think_s / budget`. Predict `log1p(min(m_class * budget, clock_before_s))`. A one-multiplier "budget only" row goes in the card as context.
   - Model: LightGBM, objective `l1` on log1p seconds, fixed params, `seed 0`, `deterministic`. Early stopping on validation, at most 2,000 rounds. Categorical: phase, speed, class. Predictions clipped to `log1p(clock_before_s)`.
   - `score(split)`: MAE on log1p seconds overall. Calibration tables by phase, speed and clock bucket (`CLOCK_BUCKET_LIMITS_S`): rows, mean actual, mean predicted, MAE, for each method. Plus median absolute error in seconds per clock bucket for both methods (review change 4). `--final` reads test. Validation is used for all tuning.
   - MLflow run in experiment `think-time`. Report JSON in `ml/data/models/think-lgbm-v1/`.
10. Train, score on validation, then one `--final` run on test.
11. Model card `ml/model-cards/think-time.md` from `TEMPLATE.md`. `ml/experiments/think-time/README.md` with the commands. One "E5 done" line in `docs/product/phase-e-decisions.md`. `ml/README.md` row for the experiment.
12. Push `feat/think-time-model`, open PR with base `feat/think-time`. Confirm CI green. Run /handoff.

## Files to create or change
- Create: `ml/src/premove_ml/think_lines.py`, `ml/src/premove_ml/think_time.py`
- Create: `ml/tests/test_think_lines.py`, `ml/tests/test_think_time.py`
- Create: `ml/model-cards/think-time.md`, `ml/experiments/think-time/README.md`
- Change: `ml/src/premove_ml/features.py` (public `position_features`), `ml/README.md`, `docs/product/phase-e-decisions.md`
- Data (gitignored): `ml/data/think/lines-v1/2026-10/{train,validation,test}/shard-NNNN.parquet`, `ml/data/models/think-lgbm-v1/`

## Tests (written first for chess logic)
Part 1, `ml/tests/test_think_lines.py`, fake engine, small Parquet fixture written in `tmp_path`:
- `engine_lines` maps a White-view and a Black-to-move score to the right `Cp`/`Mate`.
- `row_features`: one legal move gives `forced`. A 10-point gap gives `critical`. A check evasion with 2 moves gives `obvious`. A recapture with the previous move gives `obvious`. A gap under 2 gives `flexible`.
- `sample_keys` drops plies 1 and 2, returns the same rows twice, and joins the previous move.
- Rerun skips existing shards. Manifest and progress files have counts and no rows.
- One test marked to skip when Node or the engine file is missing: a real 10,000 node MultiPV 2 search returns 2 lines. CI skips it.

Part 2, `ml/tests/test_think_time.py`:
- Heuristic multipliers are per-class medians on a toy table. Predictions never pass the clock.
- Feature list excludes every outcome column and every Lichess eval column (guard test against leakage).
- Calibration table rows sum to the split size. Bucket edges match `CLOCK_BUCKET_LIMITS_S`.
- LightGBM trains on 2,000 synthetic rows and beats a constant prediction. Two runs give equal predictions.

## Done means (each check has a command and its expected result)
- `uv run pytest ml/tests -q`: all pass (186 today plus the new ones).
- `uv run ruff check ml` and `uv run ruff format --check ml`: clean. `uv run mypy ml/src`: clean.
- `uv run --package premove-ml python -m premove_ml.think_lines --limit 1000`: 3 splits written, manifest counts match.
- Full run manifest: 200,000 / 25,000 / 50,000 rows (or the reduced train size, stated in the PR).
- `uv run --package premove-ml python -m premove_ml.think_time score --final`: prints test MAE for heuristic and model and the phase table.
- `ml/model-cards/think-time.md` shows both methods on the test split with this command, the MLflow run ids and the manifest sha256.
- CI green on both PRs.

## Docs (what this change updates)
- Docstrings on every public function. Model card and experiment README. One line in `phase-e-decisions.md`. `ml/README.md` row.
- Glossary: add "Expected think time". "Line search sample" stays in the experiment README only.

## Decisions for Shrish (plain language: options, recommendation, why)
1. Where the eval gap comes from.
   - A (recommended): the product's line search (10,000 nodes, MultiPV 2) on a sample, with the product's lite WASM engine in Node, on the laptop. Same engine and depth as the product, so the model's inputs match serve time. No new dependency: `stockfish` is already pinned in npm and python-chess drives UCI.
   - B: native Stockfish on Kaggle. Faster, so more rows. But a different engine from the product, and a new binary download.
   - C: no engine. Only forced and obvious from the board. It does not meet the E5 row's baseline.
2. Sample size: train 200,000, validation 25,000, test 50,000 (recommended). About 275,000 searches. C7a measured about 28 ms per search in the browser, so about 1 h with 2 workers. The sample run measures the real rate first. LightGBM on far more rows would not help when the gap feature is the scarce part.
3. Which moves count: drop each side's first move (no increment, not a real think time, per the data card). Keep 0 s moves (premoves are real behaviour). Recommended.
4. Player tempo (the mover's earlier think times) as a feature: leave out (recommended). `ml-plan.md` does not list it, and "expected time for this position" should not depend on the player's habits. A later personal model can add it.
5. Split into two PRs (recommended). Part 1 is the job, part 2 the model and card. Each stays near the 400 line guide.

## Risks and things out of scope
- Selection bias from the dump (analysed games only) carries over. The card repeats it.
- "Number of reasonable moves" from `ml-plan.md` needs more than MultiPV 2. The product only runs MultiPV 2, so the model uses the gap and the class instead. The card says so.
- Node WASM speed on the laptop may be slower than the browser. Decision 2's fallback cuts train rows, never test.
- The laptop SSD can stall. Shards make a crash lose one shard. Check free RAM before the full run.
- Whole-second clocks: MAE on log1p seconds hides sub-second error. Fine for a time score.
- Phase is the dump's v1 approximation, not the Lichess division. Calibration by phase carries that caveat.
- Out of scope: serving the model, the product time score, ONNX export (E8), blunder risk (E6), player split.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- None. python-chess (`chess`) already drives UCI engines. The engine is the pinned `stockfish` npm package (GPL-3.0), run as a separate process through UCI, on the laptop only. Nothing ships.

## Review (Cowork, 2026-11-12)

Verdict: approved with changes. The key insight is right: the dump has no second-best line, so the plan runs the product's own line search (same engine build, same nodes, MultiPV 2) on a fixed sample. The model then sees exactly what the product has at serve time. The leakage guard test and the clip to the clock are good.

### Required changes
1. No Lichess evals as features. The product only has Lichess evals for players who analyse their games. Add `eval_before_cp`, `eval_before_mate`, `eval_after_cp` and `eval_after_mate` to the excluded list and to the leakage guard test. The best-line win chance from our own search replaces them.
2. Who starts the full run. A background process started by Claude Code can stop when the session ends. After the sample run, Claude Code prints the exact full-run command. Shrish runs it in his own PowerShell window, with the Claude desktop app quit and the laptop plugged in with sleep off. Claude Code checks `progress.json` afterwards. Resume works through the shards if anything stops.
3. Speed check before the full run. Node WASM may be slower than the browser's 28 ms. Report ms per search from the sample. If 275,000 searches at that rate take over 2 h on 2 workers, cut train first (never validation or test) and state the new size, as planned. Also report the Node process memory per worker.
4. Readable error in the card. Next to MAE on log1p seconds, give the median absolute error in seconds per clock bucket for both methods. "Off by about N seconds on a 10-minute game" is what a reader, and an interviewer, understands.
5. Engine identity in the manifest. Record the engine file's sha256 (planned) and also the `stockfish` npm version from `package-lock.json`, so the card states which build produced the gap feature.

### Decisions (all accepted as recommended)
1. A: the product's line search in Node on the laptop.
2. Train 200,000, validation 25,000, test 50,000, with the 2 h fallback on train only.
3. Drop each side's first move. Keep 0 s moves.
4. No player tempo feature.
5. Two PRs.

### Notes, no action
- Glossary: add "Expected think time". "Line search sample" is local to this experiment; keep it in the experiment README only.
- No Docker this session.
