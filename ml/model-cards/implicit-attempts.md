# Data card: implicit attempts v1

- Session: H0 (H0a, H0b1, H0b2)
- Date: 2026-12-08
- Status: final for 2026-10

## Task

Turn real games into learner data. A position after the opponent's mistake, where only one move wins and the best line is a fork, pin or hanging piece, is one attempt. The player found it or missed it. H1 (learner models) and H2 (transfer noise) read these attempts.

## Data

- Source and license: Lichess open database, standard rated games, 2026-10. CC0. Dump positions v2 (`ml/model-cards/dump-positions.md`), input sha256 `043906ebfade1bfeb7c00087590fac505370936c028525e4722e2dbd4986ae86`.
- Players: 2,500 per band, each with 10 or more analysed games in the month. Band from the median rating: low under 1600, high 1600 or more. Taken in md5 order of the player key, so the sample is fixed.
- Split: the dump's game split v1 is a column. Players appear in every split. A per-player model needs its own player split.
- Output: `ml/data/attempts/attempts-v1/2026-10/`, one row per attempt and theme. Columns: `game_id`, `ply`, `split`, `player_id`, `band`, `mover_elo`, `opp_elo`, `played_at`, `speed`, `phase`, `think_s`, `theme`, `found`, `gap`.

## Rules

`premove_ml.implicit_attempts`, attempts version v1. Thresholds come from `premove_chess.move_tags`, the product's own.

1. Opportunity: the opponent's last move lost 10 or more win-chance points (Lichess evals).
2. Critical: the product line search (10,000 nodes, MultiPV 2, ADR 0012) puts the second-best move 10 or more points behind.
3. Themes: the rule tagger (rules v2) on the best line, up to 8 plies, kept to fork, pin and hangingPiece.
4. Found: the played move lost under 5 points (Lichess evals). Else missed.

## Counts

| Count | Value |
|---|---|
| Players sampled | 5,000 (2,500 per band) |
| Players with an attempt | 4,973 |
| Median rating (low, high) | 1281, 1859 |
| Median analysed games per player (low, high) | 17, 20 |
| Opportunities searched | 464,793 |
| Attempts | 60,245 (13% of opportunities) |
| Attempts per player | median 9, max 202. 694 players have 20 or more |
| Median gap | 26.3 points |

| Band | Theme | Attempts | Found | Found rate |
|---|---|---|---|---|
| low | fork | 8,340 | 4,771 | 57.2% |
| low | pin | 2,720 | 1,517 | 55.8% |
| low | hangingPiece | 21,721 | 16,664 | 76.7% |
| high | fork | 7,689 | 5,070 | 65.9% |
| high | pin | 2,635 | 1,740 | 66.0% |
| high | hangingPiece | 17,140 | 14,562 | 85.0% |

The high band finds 8 to 10 points more often on every theme. Free pieces are found far more often than forks and pins. Both match what a learner model should see.

## Run

- Laptop, 2 engines: 30.4 ms per search, 7,213 s of search.
- Engine: `stockfish-19-lite-single.js` from the `stockfish` npm package 19.0.1, the product's build, sha256 `ccb130d7ff29408531c47d859a49f91d59d4f482d05a53eb1a3231a4f624c91a`.
- The first run ran out of the 512 MB DuckDB limit on a month-wide self-join. PR #151 reads one dump shard at a time.

## Limits

- Tag precision. On the puzzle validation split, rules v1 tag fork at precision 0.63, pin at 0.51 and hangingPiece at 0.41 (`theme-classifier.md`). Some attempts carry a theme the line does not really hold. H1 should report results per theme and treat pin with care.
- Only tactics after an opponent's mistake. A tactic the player built up on purpose is not counted. Lichess puzzles share this bias.
- Only analysed games carry evals, about 19% of eligible games. Players who ask for analysis may differ from those who do not.
- Found and missed rest on Lichess evals, whose depth varies by game. The gap rests on 10,000 nodes.
- Rule 2 drops a free piece when a second move wins nearly as much, for example a check that also wins it. Those are not puzzle-like, so they are left out on purpose.
- Few attempts per player: median 9 in one month. H1 pools players by band, and H2 adds 2026-11.
- One month. Players can appear in both test and train games.

## Reproduce

```
uv run --package premove-ml python -m premove_ml.kaggle_run push --job dump --user <name>
uv run --package premove-ml python -m premove_ml.kaggle_run fetch --job dump --user <name>
uv run --package premove-ml python -m premove_ml.implicit_attempts --month 2026-10 --workers 2
```

- Git commit: 17456365b8cafd9077f969d5acadbb597d2f804b
- MLflow run id: 1ab17a65eade489188743091b290ddd4 (experiment `implicit-attempts`)
