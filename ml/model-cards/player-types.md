# Model card: player types v1

- Session: player types study
- Date: 2026-12-21
- Status: final for October and November 2026. Not in the product.

## Task

Two questions. Do players fall into style types? Can we place a player from their first few games? The answer informs the player types in `docs/product/skill-tree-design.md`.

## Answer

- Style is real. Clock use and castling habits repeat strongly from one set of a player's games to another.
- Separate types are not there. Players form one continuous cloud with 4 unrelated style axes.
- Five pure styles describe the edges of the cloud. Most players are a mix. For 35% of players one style holds half of the mix or more.
- A player's strongest style is right 67% of the time after 20 games and 75% after 50. The most common style scores 34%.

## Data

- Source and license: Lichess open database, positions v2, 2026-10 and 2026-11 (`dump-positions.md`). CC0.
- Table: `player_games`, 5,216,089 rows for 65,628 players with 40 or more games. One row per player per game. No engine runs.
- Player split v1: md5 of `player:` and the player key, mod 100. 60 build, 20 validation, 20 test.
- Games with fewer than 10 moves by the player are left out.

## Method

1. 24 measures per game from moves, clocks and evals. Each is adjusted for rating, rating gap, colour, time control and the first 4 plies. Build players set the adjustment.
2. A measure stays when two sets of 20 games of the same player correlate at 0.5 or more.
3. Kept measures fold into axes: principal components with eigenvalue 1 or more, then varimax.
4. Groups count as real only when prediction strength, mixture gain and valley depth all beat 20 data sets with the same skew and correlations but no groups. Each player counts with 40 games.
5. Without groups, archetypes take over. The largest number of types wins where two halves of the players give the same types (mean match 0.9, lowest 0.8) and each type holds 3%.

## Results: what repeats

Correlation between two sets of 20 games, 12,963 validation players:

| Kept | Correlation | Dropped | Correlation |
|---|---|---|---|
| Pace | 0.93 | Captures | 0.50 |
| Spread of think times | 0.91 | Eval swings | 0.49 |
| Share of fast moves | 0.91 | Game length | 0.47 |
| Lowest clock | 0.87 | Queens on the board | 0.45 |
| Longest think | 0.80 | Far pawn moves | 0.44 |
| Castling move number | 0.71 | Resigning early | 0.44 |
| Castles at all | 0.64 | Saving bad positions | 0.43 |
| Castles long | 0.61 | Queen moves | 0.41 |
| Pieces past the middle | 0.56 | Down material but fine | 0.36 |
| Pawn moves | 0.54 | Uneven material | 0.28 |
| Converting good positions | 0.52 | Opening against middlegame accuracy | 0.28 |
| Pieces left at move 20 | 0.52 | Endgame against middlegame accuracy | 0.14 |

The keep rule reads build players, where captures scored 0.496.

| Axis | Low end | High end | Two sets of 20 games | 50 games |
|---|---|---|---|---|
| Rhythm | Long thinks | Even pace | 0.88 | 0.95 |
| Board | Pieces forward, converts | Pawn moves, full board | 0.64 | 0.79 |
| King | Castles short and early | Castles late, long or never | 0.77 | 0.88 |
| Speed | Slow | Fast | 0.90 | 0.96 |

No axis correlates with rating above 0.10.

## Results: are there groups?

No, at any of 9 numbers of groups from 2 to 16. No number of groups passes all three checks. The mixture gain alone does beat the no-group data (0.11 against 0.07 at best). So the cloud has some shape beyond skew and correlation, without separate groups.

A first run used two checks and passed them. That pass was wrong. Data without groups also reached the required prediction strength. The three checks above were set after that run and before the second one.

## Results: five pure styles

| Style | Share | 800 to 1199 | 2000 and up |
|---|---|---|---|
| Long thinks | 30% | 27% | 37% |
| Slow and even, pawns first | 23% | 20% | 22% |
| Pieces forward, even pace | 21% | 21% | 24% |
| Fast, pawns first, castles early | 18% | 17% | 15% |
| King stays home, full board | 8% | 14% | 3% |

Shares are over build and validation players. k-means with 8 types also passes the stability rule. Five archetypes keep the same type more often above chance (0.67 against 0.60 at 50 games).

## Results on the test split

2,037 test players with 110 or more games. The label comes from game 51 onward. Read once.

| First games | Most common | Nearest style (baseline) | LightGBM | Logistic | Logistic gain, 95% range |
|---|---|---|---|---|---|
| 5 | 34.5% | 52.8% | 55.2% | 56.3% | 1.6 to 5.4 points |
| 10 | 34.5% | 59.5% | 60.8% | 62.4% | 1.2 to 4.6 |
| 20 | 34.5% | 65.8% | 66.5% | 67.2% | -0.2 to 2.9 |
| 30 | 34.5% | 69.6% | 70.6% | 70.5% | -0.4 to 2.4 |
| 50 | 34.5% | 74.1% | 73.1% | 75.5% | 0.1 to 2.6 |

- Validation picked logistic regression. It beats the baseline clearly at 5 and 10 games. At 20 and 30 games the gain is within chance.
- LightGBM does not beat logistic regression.
- The true style is one of the top two guesses 88% of the time at 20 games and 92% at 50.
- When the model is sure (probability 0.7 or more), it is right 84% of the time at 20 games. That covers 49% of players. At 50 games it is 88% for 59% of players.
- The 16-code grid of the skill-tree design, with these 4 axes cut at the median, gives the same code 39% of the time at 20 games and 48% at 50.

## Limits

- Only games that someone asked Lichess to analyse carry evals. These games lean toward losses and sharp games.
- Rapid and classical only. Two months, so nothing here says how a style changes over a year.
- The final test needs 110 games per player. Such players are more active than most.
- The label is itself an estimate from 60 or more games. No model can reach 100%.
- The opening adjustment uses the first 4 plies only. Style that comes from an opening choice is partly removed, partly kept.
- The style names describe the numbers. No player has said whether they fit.

## Reproduce

```
uv run --package premove-ml python -m premove_ml.kaggle_run push --job players --user <name>
uv run --package premove-ml python -m premove_ml.kaggle_run push --job types --user <name>
uv run --package premove-ml python -m premove_ml.kaggle_run push --job placing --user <name>
```

`placing` scores validation players. The test read added `--final` to its arguments.

- Git commits: table 0e253e1, study 8e7621b, validation 3650e4d, test e003899 (branch commits, merged as squashes)
- MLflow runs: study 5d936c0577df4b7889d6a730c51d672c, validation 0433376c88094245ba2f4a911d924b6b, test 964d265d49434ca1ad894935b3ebb8fc

## Sources

- McIlroy-Young et al. 2021, behavioral stylometry in chess: https://arxiv.org/abs/2208.01366
- Katahira et al. 2020, clusters from skewed data: https://www.ncbi.nlm.nih.gov/pmc/articles/PMC7931870/
- Tibshirani and Walther 2005, prediction strength: https://sites.stat.washington.edu/wxs/Stat592-w2011/Literature/tibshirani-walther-prediction-strength-2005.pdf
- Drachen et al. 2014, clustering players from telemetry: https://arxiv.org/abs/1407.3950
