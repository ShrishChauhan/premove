# Data card: dump positions v1

- Session: E4
- Date: 2026-11-11
- Status: final for October 2026.

## Version v2 (H0a)

- Session: H0a, 2026-12-07. Status: final for 2026-10 and 2026-11.
- Changes from v1: the rating floor is 800 for both players, not 1600. New columns `mover_id`, `opp_id` and `played_at`.
- `mover_id` and `opp_id`: the first 16 hex characters of md5 of the lowercased Lichess name. It is a join key for H0 to H2, not anonymisation: names are public in the dump. Tables hold no names.
- `played_at`: the game start in UTC, from the `UTCDate` and `UTCTime` headers. H1 replays each player's attempts in this order. A game without a valid start counts as `bad_header`.
- Laptop slice: the first 20,000 raw games, `--shard-games 10000`. It kept 639 games, 2.7 times the v1 rate. It wrote 40,327 rows for 1,194 players. A mover under 1600 makes 60% of rows.
- Full months, from each `manifest.json`. Both inputs match the Lichess sha256.

| Count | 2026-10 | 2026-11 |
|---|---|---|
| Raw games | 95,395,628 | 95,146,393 |
| Failed speed | 78,175,855 | 77,201,873 |
| Failed rating (under 800) | 899,219 | 1,041,498 |
| BOT | 147,747 | 158,796 |
| No eval | 13,132,485 | 13,554,672 |
| Kept by the header pass | 3,040,322 | 3,189,554 |
| Parse skips | 348 | 298 |
| Rows | 202,117,982 | 210,231,950 |
| Kaggle wall time | 18,294 s | 17,247 s |

- Kernels: `premove-dump-extract` version 5 (2026-10) and `premove-dump-extract-2026-11` version 1. Commits b779446 and 926d69d. MLflow runs bebcb38dc4494f3c8dd96e10be5c71b5 (2026-10) and 9e715c5070444c28954979b46084d626 (2026-11), experiment `dump-extract`.
- About 19% of eligible games carry an eval, close to v1. The selection bias of v1 holds for both bands.
- Another month runs in its own kernel, `premove-dump-extract-<month>`. Add `--month 2026-11` to `kaggle_run push`, `status` and `fetch`. H2 uses 2026-11 for its 8 weeks.
- v1 below stays the input of E5 and E6. Its counts and Reproduce commit do not change.

## Task

Positions from rated Lichess rapid and classical games, with clock, eval, ratings and phase. E5 (think time) and E6 (blunder risk) train on them.

## Data

- Source and license: Lichess open database, standard rated games, October 2026 (`lichess_db_standard_rated_2026-10.pgn.zst`). CC0.
- Data version: 30,982,323,881 bytes, Last-Modified Mon, 02 Nov 2026 01:23:06 GMT.
- sha256 `043906ebfade1bfeb7c00087590fac505370936c028525e4722e2dbd4986ae86`. It matches Lichess `sha256sums.txt`.
- Split: split rule v1 on the game id (md5, 80 train, 10 validation, 10 test). A separate split from the puzzle split.
- Shard rule v1: shard k holds raw games k*G to (k+1)*G-1 in file order. G is 1,000,000. The month has 96 shards.
- Code: `premove_ml.dump_extract`, positions version v1. Output: `ml/data/dumps/positions-v1/2026-10/`, 2.51 GB.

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

Full month, from `ml/data/dumps/positions-v1/2026-10/manifest.json`. DuckDB counts of the shards match it.

| Count | Value |
|---|---|
| Raw games | 95,395,628 |
| Failed speed | 78,175,855 |
| Failed rating | 11,337,706 |
| BOT | 77,014 |
| No eval (passed speed, rating, BOT) | 4,620,067 |
| No clock | 0 |
| Kept by the header pass | 1,184,986 (1.24% of raw games) |
| Parse skips | 100 (96 missing eval, 4 missing clock) |
| Games with rows | 1,184,886 |
| Rows | 84,843,646 |
| Rows per split (train, validation, test) | 67,933,057, 8,435,111, 8,475,478 |
| Phases (opening, middlegame, endgame) | 22,320,256, 36,184,912, 26,338,478 |
| Speeds (rapid, classical) | 78,652,627, 6,191,019 |
| Think times clamped to 0 | 18,393 |
| Rows without an eval before (ply 1) | 1,184,886 |
| Rows without an eval after (final move of a mate or stalemate) | 141,931 |

Summaries:

- Think time per move: mean 11.7 s, median 5 s, 90th percentile 28 s (approximate quantiles).
- Mover rating: 1600 to 3063, median 1856.
- Terminations (games): Normal 1,071,967. Time forfeit 112,266. Insufficient material 437. Rules infraction 133. Abandoned 83.

The laptop slice and the Kaggle sample (first 200,000 raw games, `--shard-games 50000`) matched on every shard: 2,394 kept, 8,910 no eval, 170,481 rows.

## Run

- Kaggle CPU, 3 workers, kernel version 3: 26,316 s (7.3 h) wall time, 10,990 s of shard parsing.
- The download is the limit, not the CPU. The month streamed at about 1.2 MB/s, close to the laptop's 2 MB/s. Lichess appears to cap each connection. A faster month needs parallel Range downloads, not more workers.
- Kernel version 2 stopped at 1.34 GB on an early stream close. The sha256 check caught it. The fix (commit a27123d) resumes with Range.

## Limits

- Selection bias. Only games someone asked Lichess to analyse carry `%eval`. 4,620,067 eligible games had no eval, against 1,184,986 kept. So about 20% of eligible games are kept (21% in the slice). Analysed games lean toward games players wanted to review, often losses and sharp games. E6's blunder-risk calibration inherits this bias.
- Phase is our approximation. The product takes phase from the Lichess game division. Dumps have no division, so phase rule v1 uses piece counts and ply 20. E5 compares calibration by phase with this caveat.
- Clocks have whole-second resolution. Each side's first move has no increment, and its think time is not a real measure.
- 93% of rows are rapid. Classical results rest on 6.2 million rows.
- Players can appear in both train and test, because the split is by game. A per-player model needs a player split.
- One month only.
- 85 million rows do not fit in laptop RAM. Read the shards with DuckDB or Polars lazy scans. Exact medians over all rows fail under a 1 GB DuckDB limit. Use approximate quantiles.

## Reproduce

```
uv run --package premove-ml python -m premove_ml.kaggle_run push --job dump --user <name>
uv run --package premove-ml python -m premove_ml.kaggle_run fetch --job dump --user <name>
```

- Git commit: 38b8f468d987410e72563b9b86cadfabc3a75271
- Kaggle kernel: `shrishchauhan/premove-dump-extract`, version 3
- MLflow run id: 6789f7057b7f42579bd85bc9e12f803b (experiment `dump-extract`)
