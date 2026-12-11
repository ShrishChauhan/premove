# Study card: human-optimal moves and the Maia-2 difficulty prior (H4)

- Session: H4
- Date: 2026-12-11
- Status: final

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
Kaggle kernel `premove-human-optimal` version 2, code commit 81e31bf, Stockfish 16, 9,122 s. Report: `ml/data/human/human-optimal-v1/report.json`.

Human-optimal rate after a mistake (2,000 mistakes per band):

| Band | k | Rate | 95% interval | Alternative rate |
|---|---|---|---|---|
| 1200 | 1 | 49.5% | 47.3 to 51.7 | 13.0% |
| 1200 | 3 | 80.4% | 78.6 to 82.1 | 29.5% |
| 1200 | 5 | 88.5% | 87.0 to 89.8 | 36.8% |
| 1600 | 1 | 45.4% | 43.2 to 47.5 | 13.2% |
| 1600 | 3 | 80.5% | 78.7 to 82.2 | 32.7% |
| 1600 | 5 | 89.7% | 88.2 to 90.9 | 40.8% |

- Maia's top move is the engine best in 38.5% of 1200 mistakes and 33.6% of 1600 mistakes.
- Most human-optimal moves are the engine best itself. A move that differs from the best exists in about 1 mistake in 3 at k = 3.

Difficulty prior on 20,000 puzzles (Spearman of Maia's solution probability against puzzle rating):

| Maia rating | All | Under 1200 | 1200 to 1599 | 1600 to 1999 | 2000 and over |
|---|---|---|---|---|---|
| 1200 | -0.47 | -0.34 | -0.15 | -0.05 | -0.04 |
| 1600 | -0.47 | -0.32 | -0.15 | -0.06 | -0.04 |

Difficulty prior on H0 attempts (2,000 per band). Spearman of Maia's probability of the engine best against found:

| Band | Found rate | rho | Found rate by Maia probability fifth, low to high |
|---|---|---|---|
| 1200 | 71.1% | 0.46 | 34%, 64%, 77%, 85%, 95% |
| 1600 | 76.6% | 0.44 | 44%, 68%, 85%, 89%, 97% |

## Decision
- G12: go. The k = 3 rate is 80% in both bands, far above the 40% gate. Show Maia's top 3 moves that the engine confirms within 50 cp.
- Most hints at k = 3 repeat the engine best. G12 should say "a move players at your level find", and prefer a different move only when one exists (about 30%).
- Difficulty prior: useful. rho is -0.47 at both ratings, past the -0.3 gate. Within a 400-point puzzle band it adds little (-0.15 or weaker). The puzzle rating stays the main difficulty. Maia odds help most for real-game chances with no rating: the found rate rises from 34% to 95% across fifths.
- H1a found item difficulty to be the missing term. Maia odds are a candidate feature for that model.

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
