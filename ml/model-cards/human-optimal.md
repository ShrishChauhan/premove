# Study card: human-optimal moves and the Maia-2 difficulty prior (H4)

- Session: H4
- Date: 2026-12-11
- Status: results pending

## Purpose
G12 would show a human-optimal hint after a mistake: a move a player of the user's rating would likely find, and nearly as good as the best move. This study measures how often such a move exists. It also checks whether Maia-2's odds rank puzzles and real-game chances by difficulty.

## Definitions
- Human-optimal move: one of Maia-2's top k moves at the mover's rating, within 50 cp of the engine best, and not the move played. k is 1, 3 and 5.
- Alternative: the same, and also not the engine best. A hint that only repeats the best move adds little.
- Difficulty prior: Maia-2's probability of the solution move at a rating.

## Data
- Mistakes: dump positions v2, 2026-11, rapid games (CC0). The mover's move lost 10 or more win-chance points by the Lichess evals (`MISTAKE_DROP`). Ply 10 or later. Bands by mover rating: 1200 to 1299 and 1600 to 1699, each one Maia-2 rating bin. 2,000 per band, one per game, in md5 order from a fixed 1 in 50 game sample.
- Puzzles: 20,000 validation-split puzzles in md5 order (puzzle split v1). The position after `Moves[0]`. The solution is `Moves[1]`.
- Attempts: implicit attempts v1 (H0), 2026-11, one row per position, up to 2,000 per band. `found` comes from H0: the played move lost under 5 points.

## Method
- Maia-2 rapid model (maia2 0.11.0, MIT, https://github.com/CSSLab/maia2). `elo_self` is the mover's rating, `elo_oppo` the opponent's. Puzzles use 1200 and 1600 for both.
- Stockfish from the Kaggle image's Debian archive, 1 thread, 500,000 nodes. One full search gives the best move. A second search with `root_moves` scores Maia's top 5. Scores are centipawns from the mover's view. A restricted search that beats the full one becomes the best.
- Rates per band and k, with 95% Wilson intervals. Spearman rho with average ranks for ties.
- Code: `premove_ml.human_optimal`. Kaggle kernel `premove-human-optimal`.

## Gates (set before the run)
- G12 go: the human-optimal rate at k = 3 is 40% or more in both bands.
- Difficulty prior useful: rho against puzzle rating at -0.3 or below at both Maia ratings.

## Results
Results pending. The full run is on Kaggle (kernel `premove-human-optimal`, version 2). Fetch it with the commands below.

The Kaggle sample run (20 mistakes per band) checked the pipeline only. Its counts are too small to report.

## Limits
- Lichess evals in the dump define the mistake. The engine here may disagree on a few positions.
- 50 cp is one margin. A hint in a won position may accept more.
- Puzzle ratings come from Lichess solvers, who skew higher than the 1200 band.

## Reproduce

```
uv run --package premove-ml python -m premove_ml.human_optimal --build --dump-dir ml/data/dumps/positions-v2/2026-11 --attempts-dir ml/data/attempts/attempts-v1/2026-11
uv run --package premove-ml python -m premove_ml.kaggle_run data --job human --user <name>
uv run --package premove-ml python -m premove_ml.kaggle_run push --job human --user <name>
uv run --package premove-ml python -m premove_ml.kaggle_run fetch --job human --user <name>
```
