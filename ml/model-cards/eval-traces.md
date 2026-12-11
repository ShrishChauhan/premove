# Weak-label card: Stockfish eval term traces (H5)

- Session: H5
- Date: 2026-12-12
- Status: final

## Purpose
Stockfish 11 to 15 keep a hand-written classical eval. Its `eval` command prints one row per term, such as king safety, threats, mobility, pawns and passed pawns. This study finds which terms fall when a player makes a positional mistake, per rating band. Terms that fall often can serve as weak concept labels. G5d later checks the concept detectors against these labels. STS stays an internal test set for G5d and is not used here.

## Definitions (set before the run)
- Mistake: the mover's move lost 10 or more win-chance points by the Lichess evals (`MISTAKE_DROP`, the E4 and E6 rule).
- Control: a move that lost under 2 points, from other games of the same sample.
- Short line: 6 plies of the engine's principal variation, extended while the next move is a capture.
- Positional mistake: neither the best line (best move, then its PV) nor the played line (played move, then the reply PV) changes the mover's material balance. Material counts P 1, N 3, B 3, R 5, Q 9. Other mistakes are tactical.
- Term value: the trace's Total column (White minus Black), MG and EG, in centipawns. It is blended with our own phase: non-pawn material over 62, capped at 1, from the position before the move.
- Gap (the main measure): the blended term after the played move minus after the engine best, from the mover's view. A term falls when its gap is -25 cp or lower.
- Delta (reported beside it): the blended term after the played move minus before it, from the mover's view.
- Lift: the gap rate on positional mistakes over the gap rate on quiet controls.

## Change after the sample run
The plan first gated on the delta. The sample run (5 positional mistakes per band) showed the delta mixes in the side-to-move flip: threats and king safety rose by about 30 cp on average, since any move creates threats. The gap compares two positions with the same side to move. So the gap became the main measure before the full run. The delta stays in the report.

## Data
- Dump positions v2, 2026-11, rapid (CC0). v1 holds only players rated 1600 or more. v2 has an 800 floor, so it covers the 1200 band.
- Bands by mover rating: 1200 to 1299, 1600 to 1699 and 2000 to 2099.
- Ply 10 or later. The Lichess eval before is within 300 cp and not a mate, so the classical eval rarely takes its lazy exit. Neither position is in check. One row per game per kind, md5 order, from a fixed 1 in 50 game sample.
- 9,999 mistakes: 3,400 at 1200 and at 1600, 3,199 at 2000 (the sample ran out). 3,000 controls, 1,000 per band.

## Method
- Stockfish 11 and 15, built in the Kaggle kernel from the official tags `sf_11` and `sf_15` under `/tmp`, `ARCH=x86-64-modern`. 15 runs with `Use NNUE` off. Each binary runs as a separate process. The code sends `position fen` and `eval` and parses the text. No Stockfish code is copied, and no binary leaves Kaggle.
- Versions 12 to 14 are left out. They share the term rows with 11 and 15 (12 renamed Initiative to Winnable, kept here as `winnable`). They are retunes between the two ends.
- Short lines: the Kaggle image's Debian Stockfish 16, 1 thread, 100,000 nodes per search.
- A trace with every mobility cell at zero counts as a lazy exit. Its row drops for that version (176 rows for 11, 137 for 15). A best move that gives check has no trace, so its row has no gap (545 and 535 rows).
- Detector check (G5a): a rise in the mover's isolated, doubled and backward pawns against the pawns term delta. A fall in the mover's passed pawn edge against the passed term delta.
- Code: `premove_ml.eval_traces`. Kaggle kernel `premove-eval-traces`.

## Gate (set before the run)
Weak labels usable: for both versions, at least 3 terms other than Material and Imbalance have a gap of -25 cp or lower in 10% or more of positional mistakes, in every band.

## Results
Kaggle kernel `premove-eval-traces` version 2, code commit 217abb2, 3,620 s. MLflow experiment `eval-traces`. Report: `ml/data/traces/eval-traces-v1/report.json`.

Groups: 3,576 positional mistakes (36%), 6,423 tactical mistakes, 1,823 quiet controls. Controls with a material change in a line are left out.

Share of positional mistakes where the term's gap is -25 cp or lower (Stockfish 15, Stockfish 11 in brackets):

| Term | 1200 | 1600 | 2000 | Lift at 1600 |
|---|---|---|---|---|
| Threats | 32% (32%) | 31% (30%) | 30% (29%) | 3.8 |
| King safety | 23% (23%) | 22% (22%) | 20% (20%) | 3.7 |
| Mobility | 13% (12%) | 16% (14%) | 11% (10%) | 5.3 |
| Bishops | 3% (3%) | 4% (2%) | 3% (2%) | 4.9 |
| Rooks | 3% (1%) | 4% (2%) | 2% (0%) | 4.4 |
| Queens | 4% (0%) | 3% (0%) | 3% (0%) | 3.9 |
| Passed | 2% (2%) | 3% (2%) | 3% (3%) | 2.7 |
| Pawns | 3% (2%) | 2% (2%) | 1% (2%) | none |
| Knights | 2% (1%) | 1% (1%) | 1% (1%) | 7.4 |
| Space | 1% (1%) | 1% (1%) | 1% (1%) | 3.3 |
| Winnable | 0% (0%) | 1% (1%) | 0% (0%) | 0.7 |
| Total | 48% (47%) | 46% (45%) | 41% (41%) | 3.5 |

- "none" means no quiet control had that gap, so lift has no value.
- Tactical mistakes show the same order, a little higher: threats 35% to 41%, king safety 25% to 27%, mobility 13%.
- The delta (before to after) falls by 25 cp in about 10% of positional mistakes for threats and king safety, 3% for mobility, and under 2% for the rest.
- Detectors (Stockfish 15, positional mistakes). When the mover's weak pawns rose (175 rows), the pawns term fell in 7.4% of them, against 0.03% of the other 3,378. When the passed pawn edge fell (11 rows), the passed term fell in 27%, against 0.4%. Stockfish 11 gives 9.1% and 27%.

## Gate outcome
Pass for both versions. Threats, king safety and mobility clear 10% in every band. Exactly three terms pass, and mobility is close to the line at 2000 (11% and 10%).

## Decision
- Use three weak labels for G5d: threats, king safety and mobility, from the Stockfish 15 gap at -25 cp. Their lift over good moves is 2.3 to 5.4, so they mark mistakes, not every move.
- Pawn structure terms (pawns, passed, space) move in 3% or fewer positional mistakes. They are too sparse as weak labels at this threshold. G5d should check the pawn detectors against the pawns and passed terms directly. Where the detector fires, the term falls 60 to 250 times more often than where it does not, but recall is low.
- Versions 11 and 15 agree within 2 points on every term that passes. Versions 12 to 14 are not needed.
- The terms do not separate positional from tactical mistakes. They say what a mistake gave up, not which kind it was.

## Limits
- The Lichess evals in the dump define the mistake. The 100,000-node short line may miss a material loss deeper than 6 plies, so some positional mistakes are slow tactics.
- The phase blend is our own rule, not Stockfish's.
- Controls are often the engine best, so their gap is zero. Lift is therefore an upper bound.
- The 1 in 50 sample held only 3,199 mistakes in the 2000 band.
- One month, rapid only.

## Reproduce

```
uv run --package premove-ml python -m premove_ml.eval_traces --build --dump-dir ml/data/dumps/positions-v2/2026-11
uv run --package premove-ml python -m premove_ml.kaggle_run data --job traces --user <name>
uv run --package premove-ml python -m premove_ml.kaggle_run push --job traces --user <name>
uv run --package premove-ml python -m premove_ml.kaggle_run fetch --job traces --user <name>
```
