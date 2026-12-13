# Card: concept detectors against STS (G5d)

- Session: G5d
- Date: 2026-12-13
- Status: final.

## Purpose
The G5a detectors name positional concepts (pawn weaknesses, files, holes, outposts, rooks). This card checks them against an outside strategic test set, and tracks a hand-label check of precision.

## Data
- Strategic Test Suite STS1 to STS15, v6 EPD (`STS1-STS15_LAN_v6.epd`), from fsmosca/STS-Rating, MIT licence. Positions by Dann Corbit and Swaminathan Natarajan. 1,188 positions, sha256 `8638fdf0d0355cd498cb8002ca95feb7e9db0f5f6eb6fc9926be04a6e83673a6`. Kept in `ml/data/sts/v6/`, out of git.
- Label sheet: 50 rapid positions from dump positions v2, 2026-11, ply 16 or later, one per game, md5 order (CC0).

## Method
- A move gains a concept when the mover's count of it rises after the move.
- Theme to detector, fixed before the run: STS2 Open Files and Diagonals to rook on a file with no own pawn. STS3 Knight Outposts to knight on an own outpost. STS14 7th Rank to rook on the seventh.
- Per theme: the best move's gain rate, the mean gain rate of all other legal moves, and the lift.
- Gate, set before the run: best rate 40% or more and lift 3 or more, per theme.
- Code: `premove_ml.sts_agreement`.

## Results

| Theme | Positions | Best move gains | Other moves gain | Lift | Gate |
|---|---|---|---|---|---|
| STS14 7th Rank | 79 | 44.3% | 0.6% | 72 | pass |
| STS3 Knight Outposts | 86 | 29.1% | 1.0% | 28 | fail |
| STS2 Open Files and Diagonals | 80 | 25.0% | 3.5% | 7.1 | fail |
| STS1 Undermining (exploratory) | 85 | 3.5% | 3.2% | 1.1 | none |
| STS5 Bishop vs Knight (exploratory) | 85 | 0% | 0% | none | none |

Why STS2 and STS3 miss the rate:
- STS2: 43 of 80 best moves are bishop or queen moves along diagonals, which no detector covers. Of the 32 rook best moves, 20 (62%) gain a rook file.
- STS3: the suite also covers knight repositioning and centralization. Of 74 knight best moves, 25 (34%) land on an outpost.
- STS1: undermining attacks a pawn chain's base. It rarely creates a weak pawn at once. STS5: the gain rule cannot see "keep the bishop pair", so the measure does not fit.

## Decision
- The detectors are specific: when the best move takes a concept, other moves rarely do (lift 7 to 72).
- Coverage is partial. The gate passes for the 7th rank only. Do not claim STS2 or STS3 coverage. A diagonal detector (bishop or queen on an open diagonal) is the missing piece for STS2.
- The coach states detector facts as board facts, not as reasons a move is best. This result supports that.

## Hand labels (2026-12-13)
- Shrish labelled all 154 findings and 50 positions in the portal. Claude rechecked every finding against its rule with separate code, added 20 notes marked [Claude], changed item 146 (position 36 IQP) to incorrect and filled positions 42 and 43, at Shrish's request.
- Label rule: a board finding is correct when the board fits its rule. True but unimportant findings stay correct and get a note. A structure name is correct only when both sides' pawns fit the named pattern in a middlegame.

| Kind | Labelled | Correct | True but not meaningful (notes) |
|---|---|---|---|
| backward | 7 | 7 | 0 |
| bishop_pair | 15 | 15 | 0 |
| doubled | 15 | 15 | 0 |
| half_open_file | 15 | 15 | 7 |
| hole | 15 | 15 | 8 |
| isolated | 15 | 15 | 0 |
| open_file | 15 | 15 | 5 |
| outpost | 15 | 15 | 9 |
| passed | 15 | 15 | 0 |
| rook_file | 15 | 15 | 1 |
| seventh | 2 | 2 | 0 |
| structure | 10 | 4 | 0 |

- Missed concepts: 0 in all 50 positions. The detectors list every case their rules define.
- Structures: 6 of 10 wrong. IQP and Maroczy fire in endgames (positions 22, 27, 34). Maroczy fires with no enemy d-pawn (position 5). IQP fires with an enemy pawn blocking it (position 36). Caro-Slav in position 16 is disputed: it fits the Wikipedia Caro and Slav diagrams (c6 and e6, d-pawn traded) but Shrish marked it incorrect.
- Holes, outposts and files are true but often empty of meaning: pawn-sparse endgames, squares no piece can use, rim squares, and holes that hold the side's own pawn.

## Decision
- Rules for pawns, bishop pair and rooks stand.
- Tighten holes, outposts, files and structures before the coach states them (plan `plans/g5e-concept-rule-tightening.md`).

## Reproduce

```
uv run --package premove-ml python -m premove_ml.sts_agreement
uv run --package premove-ml python -m premove_ml.sts_agreement --sheet
uv run --package premove-ml python -m premove_ml.sts_agreement --audit
uv run --package premove-ml python -m premove_ml.audit_ui --dir ml/data/sts/label-audit-v1
uv run --package premove-ml python -m premove_ml.sts_agreement --score-audit
```
