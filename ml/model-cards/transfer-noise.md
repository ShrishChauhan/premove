# Study card: transfer noise v1 (H2)

## Purpose
The transfer check (D7) says a user's misses fell in real games. This study measures how much the miss rate moves with no training at all, on Lichess players who never used Premove. Any change it sees is noise. It sets the minimum evidence for a transfer claim.

## Data
- Implicit attempts v1 (`implicit-attempts.md`), 2026-10 and 2026-11. 118,661 attempts. CC0.
- Weeks: 7-day blocks from 2026-10-01 00:00 UTC, weeks 0 to 7. Window A is weeks 0 to 3, window B weeks 4 to 7.
- Miss: the attempt was not found. Base miss rate 26.85%.
- 3,024 players have attempts in both windows. Games per week counts games with an attempt.
- Report: `ml/data/transfer/transfer-noise-v1.json`. Code: `premove_ml.transfer_noise`, seed 20261209.

## Results
Weekly miss rate per theme stays flat (range over 8 weeks):

| Theme | Miss rate | Attempts per week |
|---|---|---|
| hangingPiece | 19.4% to 20.6% | about 8,700 |
| fork | 37.4% to 39.2% | about 3,600 |
| pin | 38.3% to 40.9% | about 1,200 |

Noise floor: one player's change in miss rate from A to B, in points:

| Games per week | Players | Attempts per window (median) | Mean | SD | 95th pct of abs change |
|---|---|---|---|---|---|
| under 1 | 649 | 2 | 1.1 | 42.2 | 96.0 |
| 1 to 2 | 1,175 | 5 | 0.4 | 30.6 | 63.1 |
| 2 to 4 | 842 | 10 | 1.0 | 20.2 | 37.3 |
| 4 and more | 358 | 22 | -0.9 | 13.0 | 26.5 |

- Power of a one-player test (one-sided, alpha 0.05) to see a real drop: 4% to 12% for 5 points, 5% to 24% for 10 points, by bucket.
- Attempts per window for 80% power: 900 for a 5-point drop, 250 for a 10-point drop.
- Placebo: fake users matched to controls by band and baseline quintile, 200 rounds. Mean estimate 0.19 points, false positive rate 4.5%. The matched design is honest.
- CUPED on a 5-point effect: theta 0.106. Window A barely predicts window B per player, so CUPED cuts the SD by under 1%. Plain power 26% at 100 users per arm, 68% at 250, 94% at 500, 100% at 1,000.

## What this means for the product
- A single user cannot prove transfer within 8 weeks. Even the most active players have about 22 attempts per window. 80% power needs 250 for a 10-point drop.
- Per-user transfer text should report direction and sample only, never "proven". The D7 check already needs 5 games (design notes). That bar is far below the noise floor here.
- Cohort claims work: 500 users per arm detect a 5-point drop with 94% power, against matched non-users.
- CUPED is not worth building for this metric. Variance comes from few attempts per player, not from stable player skill.

## Limits
- Window B for players sampled only in October has 3 days (Oct 29 to 31). Their noise is larger.
- Attempts depend on the opponent's mistakes, so their count per week varies on its own.
- Tag precision limits carry over from the attempts card, especially for pin.

## Reproduce

```
uv run --package premove-ml python -m premove_ml.transfer_noise
```
