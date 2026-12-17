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

## G5e
- Date: 2026-12-13. Plan: `plans/g5e-concept-rule-tightening.md`. PR 1 tightens holes, outposts and structures. PR 2 adds usable files, the diagonal detector and the STS rerun.
- New rules, in both ports with shared fixtures:
  - Holes: the square is empty or holds an enemy piece. The enemy has a knight or a bishop of the square's colour. The side kept a pawn on an adjacent file. None in pawn-sparse endgames: 6 or fewer pawns in all, or no queens and 2 or fewer pieces a side.
  - Outposts: the side has a knight or a bishop of the square's colour. Squares on the a and h files carry `rim` and sort last.
  - Structures: IQP needs no enemy d-pawn. Maroczy needs an enemy d-pawn on d6 or d7. No class with queens off and 2 or fewer pieces a side.
- Check on the G5d labels. A finding counts as "not meaningful" when its note says so, such as "irrelevant", "minor", "no knight" or "endgame".

| Kind | Not meaningful | Now dropped | Other correct | Now dropped |
|---|---|---|---|---|
| hole | 7 | 7 | 8 | 3 |
| outpost | 9 | 5 | 6 | 0 |

- Outposts kept: 2 rim squares (a4), now flagged `rim` as planned. 2 squares (b4, b5) remain because the side has a bishop of that colour.
- Holes dropped that were correct: position 21 White d3, position 31 Black e5 and position 50 White e4. Each has no own pawn on an adjacent file. The note on position 50 calls e4 a real king entry square. That is an endgame idea the hole rule does not cover.
- Every other kind is unchanged: 0 of its correct findings drop.
- Structures against the labels:
  - Kept and correct: position 9 Carlsbad, 19 French chain, 20 IQP, 29 King's Indian chain.
  - Dropped and incorrect: position 5 Maroczy (no Black d-pawn), 22 IQP (endgame), 27 Maroczy (endgame), 36 IQP (blocked by d5).
  - Kept but incorrect: position 34 IQP. Queens are off, but White has two rooks and a bishop, so the few-pieces rule does not apply.
  - Disputed: position 16 Caro-Slav is kept. Shrish now marks it correct.
  - Result: 8 of 9 undisputed structure labels agree, up from 4 of 10.

## G5e part 2
- Files: `usable_open_files` and `usable_half_open_files` keep a side's file only when its rook or queen stands on it or reaches it in one move. The board-only `open_files` and `half_open_files` stay.
- Open diagonals: a bishop or queen on a diagonal of 4 or more squares with no own pawn. STS2 now counts rooks on files and pieces on open diagonals.
- Structures: hidden with queens off when either side has 2 or fewer pieces (Shrish, 2026-12-13). Each concept keeps its own threshold in `few_pieces(limit, either)`.

| Kind | Not meaningful | Now dropped | Other correct | Now dropped |
|---|---|---|---|---|
| open_file | 5 | 3 | 10 | 0 |
| half_open_file | 7 | 2 | 8 | 0 |

- Structures: all 10 labels now agree. Position 34 IQP drops.
- Over parts 1 and 2: 17 of 29 not-meaningful findings drop, and 3 of 118 other correct findings drop (the holes above).

| STS theme | Best | Others | Lift | Gate |
|---|---|---|---|---|
| STS2 open files and diagonals | 48.8% | 14.3% | 3.4 | pass (was 25.0%, 3.5%, fail) |
| STS3 knight outposts | 29.1% | 1.0% | 28.3 | fail |
| STS14 seventh rank | 44.3% | 0.6% | 72.2 | pass |

- STS2 passes the lift threshold of 3 only narrowly.

## Label rounds (G5e part 3)
- Date: 2026-12-13. Plan: `plans/research-c1-label-rounds.md`. Guide: `ml/labels/guide.md`. Code: `premove_ml.label_rounds`.
- Pass 1 recomputes each guide rule with its own code, not the detectors. Pass 2 judges meaning from written heuristics. Each label is sure or unsure.
- Shrish audits a 20% sample per kind, at least 3 per kind, plus every unsure label. The portal hides Claude's label until he answers.
- Gate: Cohen's kappa on the verdict, overall 0.8 or more, no kind below 0.7.
- First use: the 50 G5d positions under the current detectors. Shrish's 154 verdicts count as a full audit. Matched by position, kind and square or file.

| Result | Value |
|---|---|
| Findings labelled | 714, 59 unsure |
| Pass 1 against the detectors | 714 of 714 agree |
| Shrish verdicts matched | 129 of 154. The other 25 dropped in G5e, his 5 incorrect among them. |
| Verdict kappa, every kind and overall | 1.0. Gate passes. |
| Meaning agreement with the notes | 120 of 129, kappa 0.63 |

- The verdict kappa is weak evidence. Every matched pair is correct on both sides, so kappa is 1.0 by convention. The first sampled round with new positions is the real test.
- Meaning misses: Claude marks 6 not meaningful that the notes leave unmarked (3 open files, 2 outposts, 1 hole). The notes call 3 minor that Claude keeps (2 half-open files, 1 rook file in an endgame).
- Not meaningful marks come from note phrases such as "irrelevant", "minor" or "no knight". An empty note counts as meaningful.
- The sample on this set is 195 of 714 (27%). The borderline is exactly 7 pawns, one above the sparse line. Holes and outposts with no knight to use them are also unsure.

## G5f reach
- Date: 2026-12-13. Plans: `plans/research-c1-concept-reach.md`, `plans/g5f-concept-reach.md`.
- Reach: the fewest moves a piece needs to a square or file on the current board, capped at 3. After Botvinnik's Pioneer and Stilman's trajectories.
- Search rules: the piece leaves its square. No move lands on an own piece. Squares in the middle of the route are empty and safe from enemy pawns. The last square may hold an enemy piece.
- `square_reach` counts knights and same-coloured bishops. `file_reach` counts rooks and queens. Usable files are now file reach 1 or less. Their output does not change.

Label check on the G5d folder, fixed before the run. A note counts as not meaningful when it says "not meaningful", "irrelevant", "minor", "no knight", "no piece", "endgame", "rim square", "weak pawn" or "not a hole".

| Holes and outposts | Labelled | Kept by G5e | Kept at reach 2 or less | Kept at reach 3 or less |
|---|---|---|---|---|
| Not meaningful | 17 | 4 | 2 | 2 |
| Meaningful | 13 | 11 | 6 | 9 |

- Not meaningful: 15 of 17 drop with reach 2. The check asked for 12. Reach adds 2 drops, both rim a4 outposts that G5e already flags.
- Meaningful: the check asked for 0 drops. Reach 2 drops 5 of the 11 G5e keeps: hole c5 (position 17), hole d3 (35), outposts d5 (31), g4 (32) and c6 (29). Reach 3 still drops c5 and d5.
- Why: c5 needs a stop on a4 or d5, both under pawn fire. The d5 bishop is shut in by its own pawns. g4 is 3 knight moves from the g5 knight.
- Result: the check fails. Holes and outposts keep their G5e output. Reach stays a function the coach can state as a fact: "can reach d5 in two moves".
- The bishop-only outposts b4 and b5 (positions 34, 47) stay. Reach 2 does not tell them apart.

Runtime: Node 24 on the laptop, 198 STS positions. Usable files, knight routes (part 2) and reach for every hole and outpost take 0.75 ms per position. The phone probe page was not run this session. Expect a mid phone to be a few times slower.

## G5f knight routes
- `knight_routes`: a knight move to an empty square safe from enemy pawns that lowers its reach to an own outpost from 2 to 1. Rim outposts and outposts an own piece holds do not count.
- One knight move lowers reach by one at most. The plan's "2 or 3 to 1" reads as "2 to 1".
- STS3 now gains on a knight outpost or a knight route. Gate fixed before the run: best rate 40% or more, lift 3 or more.

| STS theme | Best | Others | Lift | Gate |
|---|---|---|---|---|
| STS3 knight outposts | 50.0% | 1.8% | 27.4 | pass (was 29.1%, 1.0%, fail) |

- Routes add 18 of 86 best moves. STS2 and STS14 do not change.

## G5f levers
- `levers`: a pawn push, one or two squares, after which the pawn attacks an enemy pawn (Kmoch). Captures do not count.
- The plan kept levers only if STS1 lift reached 2. STS1 stays exploratory, with no gate.

| STS1 undermining | Best | Others | Lift |
|---|---|---|---|
| Weak pawns only (G5d) | 3.5% | 3.2% | 1.1 |
| Levers only | 85.9% | 4.1% | 21.1 |
| Weak pawns or levers (now) | 85.9% | 6.9% | 12.4 |

- New finding kinds `route` and `lever` join the label sheet, the guide and the independent rule check.
- On the 50 G5d positions: 816 findings, 90 levers and 12 routes among them. Pass 1 agrees with the detectors on all 816.
- Levers average about 2 per position. A round of Shrish's audit should test whether a coach would name them.

## Relevance (G5g)
Plan: `plans/g5g-concept-relevance.md`. The question: does the engine care about a finding on this board?
- Method: add one pawn that removes the concept, and one control pawn of the same colour two or more files away. Relevance is the control eval minus the edited eval, from the concept side's view. The gate uses its size.
- Engine: the product build `stockfish-19-lite-single.js` (npm 19.0.1) in Node 24. Depth 12, 1 thread, 16 MB hash, a new game before each search. Two runs gave the same rows.
- Labels: the G5d claims of six kinds (hole, outpost, open and half-open file, isolated and backward pawn). "Not meaningful" comes from note phrases. Notes marked [Claude] count too, as in label rounds.
- Gate, fixed before the run: ROC AUC 0.75 or more. The 90% keep threshold must also remove a not-meaningful finding.

| Sample | Meaningful | Not meaningful | AUC | Threshold | Not meaningful removed |
|---|---|---|---|---|---|
| All G5d claims (gated) | 51 | 29 | 0.441 | 10 cp | 1 of 29 |
| Claims the detectors still report | 49 | 11 | 0.431 | 10 cp | 0 of 11 |

- Result: fail. Relevance does not separate the two groups. It points the wrong way.
- Specificity (SARFA part 2, no gate): AUC 0.429 on 47 and 25 findings.
- Two edits found no valid square. 82 claims on 37 positions, 40 seconds with 2 engines.
- Likely reason: not-meaningful findings sit on emptier boards (median 12 pieces against 19). One more pawn moves the eval more there, whatever the concept. The control does not cancel that.
- Per kind the samples are tiny. Outposts reach AUC 0.82 on 5 and 9 findings. Open files reach 0.12 on 10 and 5. Isolated and backward pawns have no not-meaningful label.
- Small sample: 29 not-meaningful findings. One or two findings move the AUC by a few points. The gap to 0.75 is far larger.
- Decision (from the plan): keep the reach test alone. The coach does not gate concepts on this probe. A later probe needs a phase-matched control or a per-kind test.

## Contrasting pairs (G5h)
Plan: `plans/g5h-contrast-pairs.md`, from `plans/research-c1-contrasting-cases.md`. Offline picker only. No session item yet.
- Change from the source plan: the G5g relevance gate failed. Position A (matters) and B (present, does not matter) split by the label-round meaning pass plus reach.
- Source: 2891 rapid dump positions (2026-11, ply 16 on, one per game). Pairs share the rating band (400 points), material within 3 points, the same queens on or off, and neither board more than 2 points up.
- Grade A: meaningful, not borderline, reach 2 or less. Grade B: not meaningful, or no piece gets there within 3 moves. A pawn's reach counts any enemy piece that lands on it.
- Labelled check: pass 1 and pass 2 as in label rounds, then Claude read every pair as boards. Gate, fixed before the run: 85% of 30 pairs clear.

| Round | Change | Clear | Gate |
|---|---|---|---|
| 1 | first rules | 30 of 30 by code. Board reading found many wrong B boards | not scored |
| 2 | files: no sparse B, pawns: rooks, queens and the king count, B squares empty, balanced boards | 22 of 30 | fail |
| 3 | files: no king, rook or queen on a B file | 24 of 30 (80%) | fail |

- Result: fail at 80%, Claude's reading. Shrish's sample is pending: 18 pairs in `ml/data/contrast-pairs-v1/audit`.
- The code label alone said 30 of 30 each round. It shares rules with the picker, so it cannot catch the gaps. The board reading did.
- All 6 unclear pairs in round 3 fail the same way. Board A holds a bigger story than the concept: an attack on a king or a pawn about to queen.
- Files ran short: only 4 file pairs remain after the round 3 rule. Holes, outposts and pawns took their places.
- Next step (built as round 2 below): pick only quiet positions, for example with the stored dump eval near level and no check. That needs a new plan row.

### Round 2: quiet positions
Plan: `plans/g5h2-quiet-pairs.md`. Both boards of a pair must be quiet. The pair rule and grades stay.
- Check: the side to move is not in check.
- Capture: no piece of either side stands attacked and undefended, or attacked by a cheaper piece. A simple stand-in for SEE. Pins are ignored.
- Pawn: no pawn on its 6th or 7th rank.
- King: no king has the enemy queen plus a knight, bishop or rook attacking its square or the squares next to it.
- Eval: the stored `eval_before_cp` is within 150 cp of level. A mate score fails.

| Positions | Check | Capture | Pawn | King | Eval | Quiet |
|---|---|---|---|---|---|---|
| 2891 | 292 | 1264 | 151 | 89 | 636 | 459 |

- Each position counts once, under the first check it fails. The filter removes 2432 of 2891 (84%).
- 30 pairs from 459 quiet positions, seed 1: 8 hole, 7 outpost, 1 half-open file, 0 open file, 7 isolated, 7 backward.
- Claude read every pair as boards (`ml/data/contrast-pairs-v2/review.json`). 24 of 30 clear (80%). Gate fail at 85%.
- Board A with a bigger story fell from 6 pairs to 3. They hold a knight attack on a king, a pin on a king's file and a kingside melee.
- Two new failures come from reach on board B. Reach ignores castling (pair 3). It also ignores an own piece that steps off the line (pair 18).
- One pair holds two pawn endings, where every pawn counts (pair 28).
- No audit sample. The gate failed, so Shrish's round 1 sample stays the open one.
- Next step (not built): count castling and a moving blocker in reach for board B, and keep pawn endings out.

## Reproduce

```
uv run --package premove-ml python -m premove_ml.sts_agreement
uv run --package premove-ml python -m premove_ml.sts_agreement --sheet
uv run --package premove-ml python -m premove_ml.sts_agreement --audit
uv run --package premove-ml python -m premove_ml.audit_ui --dir ml/data/sts/label-audit-v1
uv run --package premove-ml python -m premove_ml.sts_agreement --score-audit
uv run --package premove-ml python -m premove_ml.label_rounds --auto-label
uv run --package premove-ml python -m premove_ml.label_rounds --score-round --audit ml/data/sts/label-audit-v1
uv run --package premove-ml python -m premove_ml.label_rounds --sample-audit --seed 1
uv run --package premove-ml python -m premove_ml.concept_relevance --engine node_modules/stockfish/bin/stockfish-19-lite-single.js
uv run --package premove-ml python -m premove_ml.contrast_pairs --build --sample-audit
```

### Shrish's sample (round 1 pairs, 2026-12-14)
- 18 pairs answered. Shrish matched Claude on 10 of 18 (56%), under the 90% rule. Round 1 pairs do not pass the human check.
- Shrish picked a position in 7 pairs and marked 11 unclear. Claude marked 6 of the 18 unclear.
- One disagreement on the answer: pair 2. Shrish sees a fast knight route to e5 in position 1 that the outpost rule did not list.
- Main finding (Shrish): reach counts a piece that arrives only to be traded off at a loss. Bad trades then look like a concept that matters. Example: pair 27, where a queen takes a2 and a rook takes the queen back.
- Next: a safe-reach test, queued at the top of `plans/research-queue.md`. The pair item waits for it.

## Safe reach (G5i)
Plan: `plans/g5i-safe-reach.md`, from `plans/research-c4-safe-reach.md`. Python only, offline. The `safe` keyword is off by default, so no detector output changes.
- `see`: static exchange evaluation by the swap algorithm. Cheapest attacker first, x-rays count, the king takes last and never onto an attacked square. Pins are ignored.
- Safe reach: every route stop and the last square must not lose material by `see`. A capture must pay for the piece it takes. This replaces the pawn-only stop test.
- Engine route check: the mover plays the route while the opponent passes. Start and end both have the opponent to move. Depth 12, 2 engines, 3 minutes. A drop of 150 cp or more is unsafe.

| Gate (fixed before the run) | Result | Verdict |
|---|---|---|
| 1. Shrish's 18 pairs: pair 27 regrades | Pair 27 stays A. The queen capture no longer counts, but the c6 knight wins a2 safely via b4 (reach 1 to 2). 11 pairs regrade, all A to B. 9 of Shrish's 12 unclear pairs regrade | fail |
| 2. Pairs both marked clear keep their grade, 90% | 3 of 5 (pairs 12 and 22 drop) | fail |
| 3. SEE agrees with the engine on 200 findings, 85% | 80.5% | fail |
| 4. STS3 with safe routes passes | 45.3%, lift 32.8 (was 50.0%, lift 27.4) | pass |
| 4. G5d holes and outposts: at most 1 new meaningful drop at reach 2 | 4 drops: holes d5 and e3, outposts d6 and f6. 6 kept fall to 2 | fail |

| Calibration | Engine safe | Engine unsafe |
|---|---|---|
| SEE safe | 128 | 6 |
| SEE unsafe on arrival | 17 | 33 |
| SEE unsafe on a stop only | 16 | 0 |

- What SEE misses (6 findings): no pins. The moved piece leaves a defensive job, or a knight walks away from a passed pawn in an endgame.
- Where the check disagrees with SEE: the opponent passes during the route, so the engine never punishes a stop. That covers 16 findings. In 10 of the 33 SEE-unsafe, engine-safe findings the piece already hangs at the start, so the drop stays small. Free moves also lift the end eval: 75 of 128 agreed safe findings show a negative drop.
- Pair pool (2891 positions): grade A falls from 15012 to 11024 findings, grade B rises from 4374 to 8907. A found square that only a losing route reaches becomes "no piece gets there", which a coach would not say.
- Exploratory, after the gates and not gated: arrival-only safe reach (stops keep the pawn test) regrades 8 pairs, all ones Shrish marked unclear, and keeps all 5 clear pairs. It still drops 3 meaningful G5d labels. Pair 27 stays A.
- Decision (from the plan): the gate fails. Safe reach stays an offline option. The pair picker keeps plain reach. No TypeScript port.
- Reproduce: `uv run --package premove-ml python -m premove_ml.safe_reach_check --pairs <contrast-pairs-v1> --labels <sts/label-audit-v1> --dump <dumps/positions-v2>`.

## Pair differential (G5h round 3)
Plan: `plans/g5h3-pair-differential.md`, from `plans/research-c3-pair-differential.md`. Offline picker only. Seed 2, output `ml/data/contrast-pairs-v3`.
- One-story check: the product engine at depth 12, MultiPV 2, 2 engines, 2.5 minutes. A board fails when the best move beats the second by 100 cp or more, or checks, or takes a piece worth 3 or more.
- No pawn endings: a board with only kings and pawns leaves the pool.
- Wide reach, board B only: castling counts as a first move, and so does an own piece that steps off a reaching piece's line. A B grade that rests on "no piece gets there" drops when wide reach finds a route within 3 moves.
- Timeout rubric: Claude wrote the biggest story on each board first, then read the concept. Shrish's notes counted: a reach that ends in a losing trade makes a pair unclear.

| Positions | Check | Capture | Pawn | King | Eval | Pawn ending | One story | Pool |
|---|---|---|---|---|---|---|---|---|
| 2891 | 292 | 1264 | 151 | 89 | 636 | 4 | 44 | 411 |

- Gap between the two best moves on 455 quiet boards: median 12 cp, 75th percentile 30 cp, 90th percentile 65 cp. 20 boards reach 100 cp.
- Wide reach removes 135 of 428 "no route" B grades in the pool: 61 holes, 33 outposts, 15 backward pawns, 10 half-open files, 8 open files, 8 isolated pawns.
- 30 pairs: 10 hole, 10 outpost, 7 isolated, 3 backward, 0 file pairs. Four kinds, so the kind gate holds.

| Gate (fixed before the run) | Result | Verdict |
|---|---|---|
| 26 of 30 clear by the timeout reading | 11 of 30 (37%) | fail |
| At least 3 kinds | 4 | pass |
| At least 100 quiet positions | 411 | pass |
| Shrish's sample, 90% agreement | not built, the reading gate failed | not run |

- No B board failed. The castling and blocker fixes closed the round 2 gaps.
- 13 of 19 unclear pairs fail on board A by Shrish's finding: the reach route ends in a losing trade. Examples: Qxa2 Rxa2 again (pair 11), Kxg6 on a defended pawn (pair 3), Nb5 into Rb8 (pair 21).
- 6 unclear pairs hold a bigger story on board A: a queen raid, an attack on a king, or a pin.
- The old reading said 24 of 30 clear. The timeout rubric and Shrish's standard are stricter, as his 10 of 18 match predicted.
- Arrival-only safe reach arm: not run. Among A boards whose finding stays in reach under safe reach, 10 of 16 read clear (63%). A whole round at that rate gives about 19 of 30, well under 26.
- Devil's advocate check: every unclear pair has a board A story or a losing route. The picker misses them, not the reader.
- Decision (from the plan): the gate fails. Contrasting pairs stop offline. No audit sample for Shrish. The story the picker missed is Shrish's: reach that rewards losing trades.
- Reproduce: `uv run --package premove-ml python -m premove_ml.contrast_pairs --build --dump <dumps/positions-v2> --engine <node_modules/stockfish/bin/stockfish-19-lite-single.js>`.

## Concept use (G5j)
Plan: `plans/g5j-concept-use.md`, from `plans/research-c3-concept-use.md`. Offline only. Folds in the matched control for G5g and lever salience.
- Use test: the product engine at depth 12, MultiPV 3, a new game before each search. A line uses a finding when the side that gains does the concept's action within 10 plies.
- Actions: a piece lands on the hole or outpost. A rook or queen ends a move on the file. The other side attacks, takes or blocks the weak pawn. The lever push is played.
- Use score: the share of the 3 lines that use the finding, weighted 3, 2 and 1.
- Matched control, no gate: the G5g edit against 4 control pawns on far files of the same board. The score is the share of controls that move the eval less.
- Labels: the 80 G5d claims G5g scored (51 meaningful, 29 not). 37 positions, 2 runs, 28 seconds with 2 engines.

| Sample | Meaningful | Not meaningful | Use AUC | Piece-count AUC | Center AUC | Control rank AUC | Not meaningful removed |
|---|---|---|---|---|---|---|---|
| G5g claims (gated) | 51 | 29 | 0.725 | 0.770 | 0.572 | 0.443 | 0 of 29 |
| Claims the detectors still report | 49 | 11 | 0.735 | 0.715 | 0.761 | 0.495 | 0 of 11 |

| Gate (fixed before the run) | Result | Verdict |
|---|---|---|
| Use AUC 0.75 or more | 0.725 | fail |
| At least 0.05 above piece count | minus 0.045 | fail |
| 90% keep threshold removes 8 or more of 29 | threshold 0, removes 0 | fail |

- Result: fail on all three.
- No line uses any of the 29 not-meaningful findings. Only 23 of 51 meaningful findings get used, so the 90% threshold falls to 0 and removes nothing.
- A "use above 0" rule would keep 23 of 51 meaningful (45%) and remove all 29. That costs too many good findings for the coach.
- Per kind, among labels with both groups: holes used 2 of 7 against 0 of 8, outposts 0 of 5 against 0 of 9, open files 5 of 10 against 0 of 5, half-open files 2 of 7 against 0 of 7.
- Isolated and backward pawns have no not-meaningful label. Lines use 14 of their 22 findings. They lift the AUC without testing the gate.
- Holes and outposts pay off late, as the plan's risk said. Depth 12 lines rarely land a piece there.
- Center check: the center rule scores 0.572 on the gated sample. Central squares do not explain the use score.
- Matched control: the concept edit beats its own controls no more often for meaningful findings (AUC 0.443). The G5g result holds with the board held fixed. A pawn edit is not a good probe for these labels.
- Two runs gave the same use score on every row. The AUC gap is 0.
- Levers: 53 of 63 levers on the labelled boards (84%) have use score 0. Engine lines rarely play them in 10 plies.
- Decision (from the plan): concepts stay ungated. Relevance work stops until a label round adds 30 or more not-meaningful findings.
- Reproduce: `uv run --package premove-ml python -m premove_ml.concept_use --audit <sts/label-audit-v1> --engine <node_modules/stockfish/bin/stockfish-19-lite-single.js>`.

## King routes (G5k)
Plan: `plans/g5k-king-activity.md`, from `plans/research-c3-king-activity.md`. Python only. No engine.
- `king_reach`: the fewest king moves to a square, up to 4. Stops are empty and no enemy piece attacks them once the king leaves. The last square is empty or holds a loose enemy pawn, checked by the G5i arrival test.
- Entry square: in the enemy half, empty or an enemy pawn, king reach 4 or less. It is on or next to an enemy pawn, or on an enemy hole by pawns alone.
- `king_routes`: with no queen on the board, a king step that lowers reach to an entry square by one. One route per step, to the nearest entry square.
- New finding kind `king_route` in the label guide and the independent rule check.
- STS11 in the v6 EPD has 70 positions, not the 100 of the source. Of these, 41 have queens off. Of the best moves, 63 are king moves.

| STS11 king activity | Positions | Best | Others | Lift |
|---|---|---|---|---|
| All (gated) | 70 | 15.7% | 0.8% | 20.6 |
| Queens off | 41 | 26.8% | 1.3% | 20.5 |
| Queens off, against other king moves only | 41 | 26.8% | 10.9% | 2.5 |

| Gate (fixed before the run) | Result | Verdict |
|---|---|---|
| STS11 best rate 40% or more | 15.7% (11 of 70) | fail |
| STS11 lift 3 or more | 20.6 | pass |
| G5d position 50 gets a route to e4 | no route | fail |

- Result: fail.
- The queens rule caps the best rate at 41 of 70 (59%). Even on the 41, routes reach 26.8%.
- The 30 queens-off misses: 20 have no entry square within 4 king moves. In 5 the best move is not a king move. In 5 the king move brings no entry square nearer.
- Against other king moves the lift falls to 2.5 times. Much of the high lift comes from king moves alone, as the plan's risk said.
- Position 50 cannot pass as written. Both queens are on, and Black's king already stands on e4 (reach 0). It is a king hunt, not an endgame entry. With the queens removed, the routes aim at g3 and g4.
- On the 50 G5d positions: 22 king routes on 9 positions. 19 positions have queens off.
- Decision (from the plan): `king_reach` stays a fact the coach can state, such as "the king reaches d5 in three moves". No TypeScript port. `king_route` stays in the label sheet for a later round.
- Reproduce: `uv run --package premove-ml python -m premove_ml.sts_agreement`.

## Label round 2 (G5l)
Plan: `plans/g5l-label-round-2.md`. Code: `premove_ml.label_round_use`. Aim: 30 or more new not-meaningful findings for relevance work, as G5j asked.
- Positions: 50 new dump positions (2026-11, rapid, ply 16 on), shuffled with seed 12, none from the G5d set.
- Claude labels every finding with both passes. Use scores come from the G5j test: depth 12, MultiPV 3, 10 plies, 2 engines.
- Claude read every hole, outpost, open file and half-open file on the board and wrote a reason for each (`review.json`). This reading sets the meaning of those kinds.
- Shrish's sample: the round 2 sampler (20% per kind, at least 3, every unsure label), cut to 40 by weighted draws. A use-0 square or file finding weighs 4.

| Kind | Findings | Use 0 | Heuristic not meaningful | Claude's reading not meaningful |
|---|---|---|---|---|
| hole | 78 | 72 | 11 | 51 |
| outpost | 53 | 43 | 19 | 30 |
| open_file | 106 | 25 | 37 | 46 |
| half_open_file | 98 | 43 | 17 | 44 |
| All four | 335 | 183 | 84 | 171 |

- All 901 findings over 16 kinds: 197 diagonals, 117 levers, 49 isolated pawns and 20 backward pawns among them. Pass 1 agrees with the detectors on all 901. 34 labels are unsure.
- Target met on the first 50 positions: 171 not meaningful. The extra 25 positions were not needed.
- The reading overrules the heuristics on 115 of 335. 101 go from meaningful to not meaningful. Most are holes and outposts no piece can reach, and files with no target.
- 14 go the other way. Rooks use entry squares in endings, and a bishop or queen already holds a hole.
- Use score against the reading: AUC 0.73 on the 335. Holes 0.583, outposts 0.652, open files 0.796, half-open files 0.714.
- Unlike G5j, lines do use some not-meaningful findings: 44 of 171. Most are open files in rook and queen endings. 56 of 164 meaningful findings have use 0.
- Sample: 40 items. 21 are use-0 square or file findings.
- Sample square and file kinds: 9 holes, 6 outposts, 6 half-open files, 4 open files.
- Sample other kinds: 5 diagonals, 4 levers, 3 isolated pawns, 1 bishop pair, 1 doubled pawn, 1 rook file.
- The 20% rate alone would give about 180 items. The cut keeps the audit to one sitting. Per-kind kappa will rest on few items.
- Next: Shrish answers the sample. A not-meaningful note marks meaning, as in round 1. Then score with `label_rounds.score`.
- Reproduce: `uv run --package premove-ml python -m premove_ml.label_round_use --dump <dumps/positions-v2> --engine <node_modules/stockfish/bin/stockfish-19-lite-single.js> --out <ml/data/label-round-2>`.

## Finding model (G5m)
Plan: `plans/g5m-combiner.md`, PR 1 of `plans/research-c5-explanation-combiner.md`. Code: `premove_ml.finding_model`. Offline only.
- Question: is a concept finding meaningful on this board? The model outputs p(meaningful).
- Features: use score, use above 0, plain reach, safe reach, the G5i arrival test for the nearest piece, pieces, phase (pieces other than pawns and kings), the center rule, and the kind. No reach caps at 4.
- King reach is left out. No labelled kind is a king route.
- Logistic regression, L2 of 1 on standardized features. Platt scaling inside each training fold. 5 folds grouped by position, seed 5. LightGBM runs as the challenger on the same folds.
- Labels: the four square and file kinds only. Isolated and backward pawns have no not-meaningful label, so they would only lift the AUC.
  - G5d: 60 findings on 34 positions, 31 meaningful and 29 not. Shrish's notes, 20 of them [Claude] notes he accepted.
  - Round 2: 335 findings on 49 positions, 164 meaningful and 171 not. Claude's reading. Shrish has not answered the sample.
- The model trains on both sources pooled. A model trained on Claude's labels learns Claude's taste. The G5d rows show how far that carries to Shrish's.
- G5d use scores: the G5j use test, depth 12, MultiPV 3, 2 engines, about 12 seconds.

| Gate (fixed before the run) | G5d (Shrish) | Round 2 (Claude) |
|---|---|---|
| Grouped AUC 0.80 or more | 0.866, pass | 0.831, pass |
| 0.05 above piece count | 0.818, margin 0.048, fail | 0.655, margin 0.176, pass |
| Calibration slope 0.8 to 1.2 | 1.188, pass | 1.311, fail |
| Brier below base-rate Brier | 0.204 against 0.255, pass | 0.169 against 0.252, pass |
| 40% of not meaningful removed at 90% recall | 18 of 29 (62%), pass | 74 of 171 (43%), pass |

- Result: fail. Each source misses one check.
- Leakage guard: round 2 AUC sits 0.035 below G5d, under the 0.05 line. No leak shows, so both sources count.
- Challenger: LightGBM scores 0.823 on G5d and 0.871 on round 2. It does not beat the logistic model by 0.03 on both, so it loses.
- Trained on one source alone: G5d 0.886, round 2 0.829.
- Best single signal: piece count on G5d (0.818), use on round 2 (0.73). The combined model adds 0.048 and 0.101. The signals do not share one failure.
- Slope above 1 on round 2: the pooled model is too cautious there. Its p sits too near the middle.
- Single signal AUC, G5d then round 2: use 0.645 and 0.73, plain reach 0.223 and 0.302 (lower reach means meaningful), safe reach 0.343 and 0.289, arrival 0.604 and 0.622, phase 0.802 and 0.662, center 0.662 and 0.55.
- Piece count on these 60 G5d rows scores 0.818, above the 0.770 G5j found on all 80 claims.

| Weight (standardized, pooled fit) | Value |
|---|---|
| pieces | 1.047 |
| use | 0.783 |
| plain reach | -0.553 |
| center | 0.339 |
| outpost kind | 0.213 |
| safe reach | -0.177 |
| arrival | 0.088 |
| open file kind | 0.083 |
| used | 0.069 |
| phase | 0.063 |
| half-open file kind | -0.038 |

- Decision (from the plan): concepts stay ungated. PR 2 (move model) does not start.
- Reproduce: `uv run --package premove-ml python -m premove_ml.finding_model --audit <sts/label-audit-v1> --round <label-round-2> --engine <node_modules/stockfish/bin/stockfish-19-lite-single.js>`.

## MATE quality (G6a)
Plan: `plans/g6a-mate-quality.md`, steps 1 to 3 of `plans/research-c6-external-labels.md`. Code: `premove_ml.mate_sample`. Offline only.
- Licence: unconfirmed. The card has an "mit" tag, but there is no LICENSE file and no licence in the paper. Shrish allowed offline research only. See the licence audit in `docs/product/architecture-stack-and-costs.md`.
- Data: the strategy zip, 16 files, 1,365,488 items. Each item holds a FEN, two candidate moves with one explanation each, and the move MATE marks better.
- Sample: 100 items drawn over all files with seed 6. Judgements are kept per item in `ml/data/mate/quality-v1` (gitignored).
- Reading: Claude checked each explanation against the board with python-chess facts. Facts: capture, SEE after the move, squares the piece attacks before and after, check, new targets, pawn wing.
- Main unit: the explanation of the better move. A prior would learn that one as the main reason.

| Gate (fixed before the run) | Result |
|---|---|
| 70 or more of 100 hold on the board | 46 hold, 28 partly, 26 no. Fail (74 even with partly) |
| Text written per position, not one template per group | Fail. A rule template, see below |

- Template finding: 2,730,976 explanations use 200 distinct sentences. Activity, king safety, material and structure have 20 each. Space has 20 sentences with a slot for side and one for wing (120 strings).
- Each sentence within a group appears at a near equal rate (activity 88,505 to 89,426). The sentence is a random draw.
- A five-branch move-type rule gives the group on 200 of 200 sample explanations:
  - pawn takes pawn: structure
  - other pawn move: space, with the side and wing filled in
  - capture of a higher-valued piece: material
  - capture on a defended square within 2 of the enemy king: king safety
  - anything else: activity
- No explanation names a square, a piece or a plan on this board. Per position: 0 of 200.
- So MATE's groups restate the move type. Our own facts already compute it. A prior would teach our rules back, the risk the research plan named.

| Group (tag map) | Our fact kinds | Better moves | All 200 | Full set |
|---|---|---|---|---|
| Activity | outposts, files, diagonals, routes, reach. In MATE it is the catch-all | 67 | 126 | 65.2% |
| Space | none. Gap | 14 | 16 | 8.4% |
| King safety | king reach, king entry, attacks near the king | 8 | 38 | 16.3% |
| Material | material balance, captures, SEE | 6 | 8 | 6.5% |
| Structure | pawn weakness kinds, levers | 5 | 12 | 3.6% |

- Hold rate by group (better moves): structure 5 of 5, material 6 of 6, space 13 of 14 (1 partly).
- King safety 3 of 8 (5 partly). Activity 19 of 67 (22 partly, 26 no).
- The groups that hold are true by construction: the rule that picks the group also makes the claim true.
- Activity fails most. A queen check or a hanging rook move gets the same "more control" sentence as a real improvement.
- Examples (paraphrased):
  - A knight takes a rook with check. The text says a smaller piece trades for a bigger one. Holds.
  - Black plays f7-f6 and hits a centre knight. The text says Black gains kingside space. Partly: the pawn stays on its third rank and the reason is the attack.
  - A queen moves with check and keeps the same number of squares. The text says it gains board control. Partly.
  - A rook moves to the seventh rank, where it can be taken for nothing. The text says it gains control. No.
- Decision: MATE drops as a label source. Step 4 (prior for combiner PR 2b) does not run.
- Space stays a gap in our fact kinds. No MATE label fills it, since MATE's space is any pawn push.
- Reproduce: `uv run --package premove-ml python -I -m premove_ml.mate_sample --zip <ml/data/mate/v1/strategy.zip> --out <ml/data/mate/quality-v1>`. About 30 seconds.

## Public annotations (G6f)
Plan: `plans/g6f-public-annotations.md`, from `plans/research-c7-public-annotations.md`. Code: `premove_ml.public_annotations`. Offline only.
- Licence: comment text belongs to its authors. Shrish accepted the risk on 2026-12-14 for labels only. Rows keep the study id, FEN, move, tag, first-named flag and phase. No text.
- Source: the official Lichess study export, one request at a time, browser user agent, no token. At most 400 chapters per account.
- Seeds: 55 accounts picked by hand, then one widening with 30 titled players from the top lists that have 3 or more public studies. 52 of 85 accounts had public chapters.
- Read: 1,535 studies, 8,276 chapters, 54,509 comments. 3,046 comments name a tag phrase. 523 comments pass a board check, 17% of the tagged ones.
- Rows: 532 from 111 studies on 19 accounts. Many comments are in other languages, or name moves and evaluations only.

| Tag | Rows | Read: main point |
|---|---|---|
| threat_stopped | 104 | 5 of 15 |
| passed_pawn | 93 | 21 of 25 |
| lever | 91 | 18 of 20 |
| open_file | 54 | 6 of 8 |
| isolated_pawn | 44 | 8 of 8 |
| king_safety | 40 | 4 of 7 |
| doubled_pawn | 31 | 4 of 5 |
| half_open_file | 31 | 5 of 5 |
| hole | 16 | 2 of 4 |
| rook_on_seventh | 11 | 2 of 2 |
| backward_pawn | 9 | none drawn |
| outpost | 8 | 1 of 1 |

| Gate (fixed before the run) | Result |
|---|---|
| 3,000 board-checked rows, one widening allowed | 532 after the widening. Fail |
| Claude's read: the tag is the main point in 75 of 100 | 76 of 100. Pass |
| Move model gains 5 points top-1 with the rows | Not run. No move model exists, since G5m failed. Not met |

- Result: fail on the count. The read shows the method is precise enough. The source is too thin at this scale.
- Threat stopped is the weak tag. "Stop" and "prevent" often name an idea the move fails to stop, or another move. Pawn kinds, levers, passed pawns and files hold well.
- First-named tag per phase, the evidence the plan keeps for the G12 order:
  - Opening (86 rows): lever 24, threat stopped 20, isolated pawn 11.
  - Middlegame (319 rows): threat stopped 61, lever 61, open file 40, passed pawn 29.
  - Endgame (127 rows): passed pawn 63, threat stopped 23.
- People name structure first in these rows. The tags cover only our kinds, so material and tactics are absent by design.
- The read pool held 5% of rows at first, which gave 30 items. A second pass over the 19 productive accounts kept 25% (132 items). It rebuilt the same 532 rows. `--score` then deleted the pool and the read items.
- Decision: no rows feed a model. The counts stand as G12 evidence. A larger collection needs more English teaching accounts. That is a new plan, not a rerun.
- Reproduce: `uv run --package premove-ml python -I -m premove_ml.public_annotations --seeds <seeds.txt> --out <ml/data/public-annotations-v1>`, then `--draw`, Claude's `read.csv`, then `--score`. About 45 minutes for 85 accounts.

## Slow slides (c8)
Plan: `plans/research-c8-slow-slides.md`. Code: `premove_chess.slides`, `premove_ml.slide_audit`. Offline only.
- Question: does win chance lost over several quiet moves tell a positional story? Single mistakes are mostly tactical.
- Rule: a run of 3 to 8 own moves, none 10 points or more, starting between 20 and 80. The net loss to the next own move is 10 points or more, with equal material at both ends. Two own moves later the mover is still 8 points down. Overlapping runs merge and keep the biggest net.
- Detector diff: `concepts` findings for both sides that appear or go between the slide's start and end.
- Sample: dump positions v2, 2026-11, rapid, bucket 12, seed 12. 15 slides each at 1200 and 1600, one per game. Start and end re-scored at depth 12 with the product engine, 2 engines.
- Gates: noise 25 of 30 keep 8 points (pass). Read 27 of 30 positional (pass). Name 6 of 30 (fail).
- Misses: two hidden tactics and one king hunt. The diff has no words for time, levers, passive rooks or wandering pieces.
- Frame test: outpost v3 on inaccuracies reads 21 of 30, pawn v1 reads 9 of 30. Both fail the gate of 24.
- Decision: slides go on as a unit with no concept name. Concept tags stay offline.
- Reproduce: `uv run --package premove-ml python -m premove_ml.slide_audit --dump <dumps/positions-v2> --engine <node_modules/stockfish/bin/stockfish-19-lite-single.js> --out <ml/data/slide-audit-v1>`. About 12 minutes.

## Pawn weakness contrast (G6c)
Plan: `plans/g6c-pawn-weakness.md`. Code: `premove_chess.pawn_contrast`, `premove_ml.pawn_audit`. Offline only.
- Question: when a move is a mistake, does a pawn weakness it creates explain it? The engine picks both lines. The detectors name the weakness.
- Rule v1: the played move leaves the mover a new isolated, doubled or backward pawn that is not passed. The best line's first 4 plies leave none. The weakness still stands after the reply line's first 4 plies.
- Tactic filters from the outpost rounds: no capture, check or promotion in 4 plies of either line, except a take-back on the played square. Nothing of the mover loose by SEE before the move. After it, the other side wins no more than the played move took. No ending.
- Sample: dump positions v2, 2026-11, rapid, ply 16 on, bucket 10, seed 10, fresh games. Mover drop of 10 points or more. One row per game. Lines at depth 12 with the product engine, 2 engines.
- Read: Claude reads each row on the board. Agree when the weakness is a real part of why the played move is worse.
- Result: 8 of 30 agree. Gate (24 of 30) fails.
- Misses: the pawn was weak before it moved (7, a rule flaw), levers and closed files (4), tactics and trapped pieces (3), king safety (3), piece activity (3), the wrong pawn named (2).
- Dev-set check: with the moved-pawn fix and a reply-line use check, 7 of the 10 rows left agree. Under the gate on its own fitting rows.
- Decision: no move tag, card or coach fact. The rule stays for offline audits.
- Reproduce: `uv run --package premove-ml python -m premove_ml.pawn_audit --dump <dumps/positions-v2> --engine <node_modules/stockfish/bin/stockfish-19-lite-single.js> --out <ml/data/pawn-audit-v1> --bucket 10 --seed 10`. About 3 minutes.

## Concept contrast (G6)
Plan: `plans/g6-concept-relevance.md`. Code: `premove_chess.concept_contrast`, `premove_ml.outpost_audit`. Offline only.
- Question: when a move is a mistake, does the best move's outpost explain it? The engine picks the move. The detector names the outpost.
- Rule v1: the best move puts a knight or bishop on a non-rim own outpost, the played move puts none on one, and the best line's first 4 plies hold no capture, check or promotion.
- Rule v2 adds: no piece of the mover can be taken for a gain by SEE, before the move or after the played move, and no ending (`few_pieces` for either side).
- Rule v3 adds: the outpost piece still stands on its square after the best line's first 4 plies, and the reply line after the played move holds no capture in its first 4 plies.
- Sample: dump positions v2, 2026-11, rapid, ply 16 on, mover drop of 10 points or more from the stored evals. One row per game. Best and reply lines at depth 12 with the product engine, 2 engines.
- Read: Claude reads each row on the board. Agree when the outpost is a real part of why the best move is better.

| Round | Rule | Sample | Agree | Gate (24 of 30) |
|---|---|---|---|---|
| 1 | v1 | bucket 6, seed 6 | 13 of 30 | fail |
| 2 | v2 | bucket 7, seed 7, fresh games | 18 of 30 | fail |
| 3 | v3 | buckets 8 and 9, seed 8, fresh games | 17 of 30 | fail |

- Round 1 misses: the played move hangs material or walks into a tactic (7), the best move rescues an attacked piece (4), endings with a passed pawn (4), prophylaxis (2).
- Round 2 misses: a tactic after the played move that SEE does not see (4), defence of an entry square (3), passed pawns with 3 pieces a side (3), the outpost piece traded off at once (2).
- Round 3 misses: tactics with checks or a 2-ply best line (5), defence or prophylaxis (4), a played move that weakens the king while the outpost move follows anyway (2), endings with queens or one rook (2).
- In bucket 8, rule v3 fires on 17 of 855 candidates. Precision did not rise.
- Decision: no move tag, card or coach fact. The rule stays for offline audits. Next: pawn weaknesses the played move creates (option C).
- Reproduce: `uv run --package premove-ml python -m premove_ml.outpost_audit --dump <dumps/positions-v2> --engine <node_modules/stockfish/bin/stockfish-19-lite-single.js> --out <ml/data/outpost-audit-v2> --seed 7 --bucket 7`. About 8 minutes. Round 3 uses `--seed 8 --bucket 8`, then `--bucket 9 --limit 13`. About 12 minutes in all.
