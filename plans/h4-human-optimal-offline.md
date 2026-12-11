# Plan: H4, human-optimal moves and the Maia-2 difficulty prior

- Status: done 2026-12-11. Kaggle run finished. G12 go, recorded in the card.
- Session: H4 (Phase H), stream B worktree.
- Branch: `feat/human-optimal-offline`
- Date: 2026-12-11

## Goal
- G12 would show a human-optimal hint: a move a player of the user's rating would likely play, and nearly as good as the best move. H4 measures how often such a move exists, before G12 builds it.
- Maia-2 gives the odds that a player of a rating plays a move. H4 checks whether those odds work as a difficulty prior for puzzles and for real-game chances.
- Done means: a card with both rates, and a go or no-go for G12.

## Definitions
- Human-optimal move: one of Maia-2's top k moves at the mover's rating, within 50 cp of the engine best, and not the move played. k is 1, 3 and 5.
- Alternative human-optimal move: the same, and also not the engine best. The card reports it beside the main rate.
- Difficulty prior: Maia-2's probability of the solution move at a rating.

## Data (no new extraction)
1. Mistakes: dump positions v2, 2026-11, rapid only. The mover's move lost 10 or more win-chance points (`MISTAKE_DROP`) by the Lichess evals. Bands by mover rating: 1200 to 1299 and 1600 to 1699, which are single Maia-2 rating bins. 2,000 per band, one per game, in md5 order.
2. Puzzles: 20,000 validation-split puzzles in md5 order. The position after `Moves[0]`. The solution move is `Moves[1]`.
3. Attempts: implicit attempts v1 (H0), 2026-11, one row per position. The same two bands, up to 2,000 per band. `found` comes from H0.

The laptop builds these three small Parquet files with DuckDB. `kaggle_run data --job human` uploads them as the private dataset `premove-human-optimal-v1`.

## Method (`ml/src/premove_ml/human_optimal.py`, new)
1. Maia-2 rapid model at `elo_self` = the mover's rating and `elo_oppo` = the opponent's. Puzzles use 1200 and 1600 for both.
2. Engine: Stockfish, 1 thread, 500,000 nodes. One search finds the best move and its eval. A second search with `root_moves` scores Maia's top 5 moves. Scores are centipawns from the mover's view, mate as 100,000.
3. Rates per band and k, with a 95% Wilson interval.
4. Spearman rho, average ranks for ties:
   - puzzles: Maia probability against puzzle rating, overall and per puzzle rating band of 400 points, for each of the two Maia ratings;
   - attempts: Maia probability of the engine best move against `found`, per band, plus found rate by Maia probability quintile.
5. Output: `human-optimal-v1/report.json`, `rows.parquet` (no names, no player ids) and `manifest.json`. `fetch` logs one MLflow run in `human-optimal`.

## Gates (set before the run)
- G12 go: the human-optimal rate at k = 3 is 40% or more in both bands. Otherwise no-go.
- Difficulty prior useful: rho against puzzle rating at -0.3 or below at both Maia ratings.

## Kaggle job
- New job `human` in `kaggle_run`: kernel `premove-human-optimal`, 4 workers, `--engine /usr/games/stockfish`.
- `job.json` gains two optional lists. `apt`: Debian packages the kernel installs (`stockfish`). `no_deps`: packages pip installs with `--no-deps --ignore-requires-python` (`maia2==0.11.0`). Kaggle runs Python 3.13, and maia2 0.11.0 declares Python below 3.13 and torch below 2.9. The Kaggle image has torch. The kernel installs maia2's other imports unpinned: einops, gdown, pyyaml, pyzstd, pandas, tqdm.
- maia2 downloads its rapid weights from Google Drive and checks their sha256. Kaggle has internet on.
- Laptop runs use `--limit 5`, the product engine in Node, and a fake Maia (`--fake-maia`), since maia2 needs torch and Python 3.12.

## Steps (tests first, synthetic data)
1. `ml/tests/test_human_optimal.py` with a fake Maia and a fake engine:
   - `band_of` maps ratings to bands and None.
   - `top_moves` orders by probability, ties by move.
   - `score_moves` reads mover-view scores from a fake engine, mate as 100,000, best never below a candidate.
   - `has_human_optimal` excludes the played move, keeps a move at exactly 50 cp, and drops one at 51.
   - `rates` counts per band and k, with Wilson bounds.
   - `spearman` is 1 and -1 on monotone data, handles ties, and is None on a constant input.
   - `run` end to end on tiny Parquet inputs writes the report and the manifest.
2. The module and its CLI: `--build` (laptop inputs), then the run with `--out-dir`, `--workers`, `--limit`, `--commit`, `--no-mlflow`, `--engine`, `--nodes`, `--fake-maia`.
3. `kaggle_run`: the `human` job, `data --job human`, `apt` and `no_deps` in `job.json`. `ml/kaggle/kernel.py` installs them. Tests in `test_kaggle_run.py`.
4. Laptop run with `--limit 5`, then `kaggle_run data --job human` and `push --job human`.
5. Card `ml/model-cards/human-optimal.md`, with results or a results pending section.

## Not in scope
- The G12 hint in the product. Maia-2 in the browser. Maia features in the blunder model.

## Size
- About 380 lines of code, plus tests.

## Dependencies
- maia2 0.11.0 (MIT, CSSLab, https://github.com/CSSLab/maia2). Reason: the human move model at a rating. No existing tool predicts human moves. Kaggle only, through `job.json`. Not in `pyproject.toml`, so the laptop and CI never install torch.
- Stockfish from the Kaggle image's Debian archive (GPL-3.0). Run as a separate UCI process, never linked or copied. The laptop uses the product's npm build.

## Docs
- `ml/model-cards/human-optimal.md` (new), `ml/README.md` (the human job), `docs/product/design-notes.md` (one line), `docs/process/session-log.md` (one line). HANDOFF.md stays for stream A.

## Self-review (docs/process/review-checklist.md)
1. Scope: H4 row only. Pass. 2. Fixed decisions: Maia-2 and Stockfish stay offline here. Pass.
3. Dependencies: maia2 with reason, license and Kaggle-only install. Pass.
4. License: maia2 MIT. Stockfish GPL runs as a separate process, no code copied. Pass.
5. Security: no secrets. The kaggle CLI reads its own token. Pass.
6. Tests first, named above. Pass. 7. Done means: card with both rates and the G12 call. Pass.
8. Size: near 400 with the job changes. Pass. 9. No speculative code: `apt` and `no_deps` serve this job. Pass.
10. Plain language. Pass. 11. Docs step listed. Pass.
