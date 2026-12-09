# Plan: H2, transfer noise floor and power

- Status: done. Built and run on 2026-12-09.
- Session: H2 (Phase H), after G2a and G2b. H2a (#150) made the 2026-11 dump.
- Branch: `feat/transfer-noise`
- Date: 2026-12-09

## Goal
- The transfer check (D7) claims a user's miss rate in real games fell. H2 measures how much that rate moves with no training at all, on players who never used Premove.
- Row: weekly miss rate per theme over 8 weeks. Noise floor and power per games-per-week bucket. The within-user estimator on non-users. Matched-control placebo. CUPED simulation on a 5-point effect. A card with the minimum games for a claim.

## Data (no new extraction)
- Attempts v1 for 2026-10 and 2026-11 (`ml/data/attempts/attempts-v1/`). 60,245 and 58,416 attempts.
- The months sample players separately. 2,428 players appear in both. Per-player work uses them. Weekly rates use everyone.
- Weeks: 7-day blocks from 2026-10-01 00:00 UTC, weeks 0 to 7 (to 2026-11-25). Window A is weeks 0 to 3, window B weeks 4 to 7.
- Miss: the attempt was not found. Games per week: distinct games with an attempt, over 8 weeks.

## Steps (tests first, synthetic data)
1. `ml/tests/test_transfer_noise.py`:
   - `windows`: week to A, B or neither.
   - `players`: per-player attempts and misses in A and B, games per week.
   - `noise_floor`: with equal true rates, the mean diff is near 0 and the 95th percentile of the absolute diff shrinks as attempts grow.
   - `power`: a 0 effect detects at about alpha. A large effect with many attempts detects near 1.
   - `placebo`: random fake users matched by band and baseline give a false positive rate near alpha.
   - `cuped`: on correlated synthetic data, CUPED variance is below the plain estimator's, and both are unbiased for a known effect.
2. `ml/src/premove_ml/transfer_noise.py`: those functions (numpy, fixed seed) and a CLI that reads both months with DuckDB, writes `ml/data/transfer/transfer-noise-v1.json`, and logs one MLflow run.
3. Run it on the laptop (minutes). Card `ml/model-cards/transfer-noise.md` with the minimum games and users for a claim.
4. Docs: ml-plan line, design-notes, glossary (Noise floor exists, add CUPED), HANDOFF.md, session log. PR, merge.

## Not in scope
- Changing the D7 transfer check thresholds in the product. The card recommends. A later session applies it.

## Size
- About 300 lines of code plus tests.

## Dependencies
- None. numpy and duckdb are already ml dependencies.

## Self-review (docs/process/review-checklist.md)
1. Scope: H2 row only. Pass. 2. Fixed decisions: pass. 3. Dependencies: none. Pass.
4. License: CC0 data. Pass. 5. Security: no names stored, hashed ids only. Pass.
6. Tests first on synthetic data. Pass. 7. Done means: card with minimums. Pass.
8. Size: under 400. Pass. 9. No product change. Pass. 10. Plain language. Pass. 11. Docs listed. Pass.
