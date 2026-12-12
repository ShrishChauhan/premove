# Plan: G5d, STS agreement and the hand-label sheet

- Status: done 2026-12-13. Hand labels pending.
- Session: G5d (Phase G). G5a to G5c and H5 are merged. Shrish approved the STS download on 2026-12-12.
- Branch: `feat/sts-agreement`
- Date: 2026-12-13

## Goal
- Check the G5a concept detectors against an outside strategic test set, and give Shrish a 50-position label sheet for detector precision.

## Data
- STS1 to STS15 v6 EPD, from fsmosca/STS-Rating (MIT licence file, positions by Dann Corbit and Swaminathan Natarajan). 1,188 positions. Stored under `ml/data/sts/v6/` (gitignored) with its sha256 and source commit. Each position lists up to 10 moves with points (100 for the best).
- Label sheet: 50 positions from dump positions v2, 2026-11, ply 16 or later, in md5 order. Real games, CC0.

## Design
- New `premove_ml/sts_agreement.py`:
  - Parse each EPD line: FEN, theme from `id`, moves (`c9`, UCI) and points (`c8`).
  - A move "gains" a concept when the mover's count of it rises after the move.
  - Theme to detector, fixed before the run:
    - STS2 Open Files and Diagonals: rook on an open or half-open file.
    - STS3 Knight Outposts: knight on an own outpost.
    - STS14 7th Rank: rook on the seventh.
  - Per theme: gain rate of the best move, gain rate of all other legal moves, and lift.
  - Exploratory, no gate: STS1 Undermining against new enemy weak pawns. STS5 Bishop vs Knight against the bishop pair.
- `--sheet` writes `label-sheet-v1.csv`: FEN, side to move, a Lichess editor link, and each detector finding in words. Columns for Shrish: correct (y/n) per row and missed concepts.
- Report: `ml/data/sts/agreement-v1.json`. Card: `ml/model-cards/concepts.md` gains a section. After Shrish labels the sheet, `--score-sheet` gives precision per detector (later).

## Gate (fixed before the run)
- For each of STS2, STS3 and STS14: the best move gains the concept in 40% or more of positions, with a lift of 3 or more over other legal moves.

## Steps (tests first)
1. `ml/tests/test_sts_agreement.py`: EPD parsing, the gain rule on hand-built positions (rook to open file, knight to outpost, rook to seventh), the rate table, sheet rows.
2. Code, run, card. Docs, PR, merge.

## Size
- About 250 lines plus tests.

## Self-review (docs/process/review-checklist.md)
1. Scope: G5d. Pass. 2. Fixed decisions. Pass. 3. Dependencies: none. Pass.
4. License: MIT repo. The EPD stays out of git. Pass. 5. Security: no endpoint. Pass. 6. Tests first. Pass.
7. Done means: agreement on the card and the sheet sent. Hand labels come later. Pass. 8. Size: under 400. Pass.
9. No speculative code: sheet scoring waits for labels. Pass. 10. Plain language. Pass. 11. Docs. Pass.
