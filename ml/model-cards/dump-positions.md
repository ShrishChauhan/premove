# Data card: dump positions v1

- Session: E4
- Date: 2026-11-10
- Status: draft. Full counts pending until the Kaggle run ends.

## Task

Positions from rated Lichess rapid and classical games, with clock, eval, ratings and phase. E5 (think time) and E6 (blunder risk) train on them.

## Data

- Source and license: Lichess open database, standard rated games, October 2026 (`lichess_db_standard_rated_2026-10.pgn.zst`, 30,982,323,881 bytes). CC0.
- Data version: sha256 checked against Lichess `sha256sums.txt`. Pending in `ml/data/dumps/positions-v1/2026-10/manifest.json`.
- Split: split rule v1 on the game id (md5, 80 train, 10 validation, 10 test). A separate split from the puzzle split.
- Shard rule v1: shard k holds raw games k*G to (k+1)*G-1 in file order. G is 1,000,000.
- Code: `premove_ml.dump_extract`, positions version v1.

## Filters

In order. The manifest counts each one.

1. `speed`: rapid or classical. Lichess estimate base + 40 x increment seconds: rapid 480 to 1499, classical 1500 or more.
2. `rating`: both players rated 1600 or more.
3. `bot`: no BOT player.
4. `no_eval`: no `%eval` in the game.
5. `no_clock`: no `%clk` in the game.
6. Parse skips: a move without `%clk`, a move without `%eval` (except the last move of a mate or stalemate), illegal moves.

All terminations are kept. `termination` is a column.

## Columns

One row per ply, for the position before the move. Evals are from White's view.

`game_id`, `split`, `ply`, `speed`, `base_s`, `inc_s`, `fen_before`, `uci`, `mover`, `mover_elo`, `opp_elo`, `clock_before_s`, `clock_after_s`, `opp_clock_s`, `think_s`, `eval_before_cp`, `eval_before_mate`, `eval_after_cp`, `eval_after_mate`, `pieces`, `phase`, `result`, `termination`.

## Counts

Laptop slice, first 200,000 raw games, `--shard-games 50000`:

| Count | Value |
|---|---|
| Raw games | 200,000 |
| Failed speed | 165,602 |
| Failed rating | 22,880 |
| BOT | 214 |
| No eval (passed speed, rating, BOT) | 8,910 |
| Kept by the header pass | 2,394 |
| Parse skips | 1 (missing eval) |
| Rows (train, validation, test) | 170,481 (137,482, 17,760, 15,239) |
| Think times clamped to 0 | 23 |
| Phases (opening, middlegame, endgame) | 45,010, 73,349, 52,122 |
| Speeds (rapid, classical) | 160,231, 10,250 |

Full month: pending.

## Limits

- Selection bias. Only games someone asked Lichess to analyse carry `%eval`. In the slice, 8,910 games passed speed, rating and BOT but had no eval, against 2,394 kept. So about 21% of eligible games are kept. Analysed games lean toward games players wanted to review, often losses and sharp games. E6's blunder-risk calibration inherits this bias.
- Phase is our approximation. The product takes phase from the Lichess game division. Dumps have no division, so phase rule v1 uses piece counts and ply 20. E5 compares calibration by phase with this caveat.
- Clocks have whole-second resolution. Each side's first move has no increment, and its think time is not a real measure.
- Players can appear in both train and test, because the split is by game. A per-player model needs a player split.
- One month only.

## Reproduce

```
uv run --package premove-ml python -m premove_ml.kaggle_run push --job dump --user <name>
uv run --package premove-ml python -m premove_ml.kaggle_run fetch --job dump --user <name>
```

- Git commit: pending
- Kaggle kernel version: pending
- MLflow run id: pending
