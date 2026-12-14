# Label guide for concept findings

Every label round uses this guide. Claude and Shrish label by the same rules.

## Two fields per finding
- Verdict: correct when the board fits the kind's rule below. Importance does not change the verdict.
- Meaning: meaningful or not meaningful. A true finding that a coach would not mention is not meaningful.
- Confidence (Claude only): sure, or unsure when a meaning heuristic is borderline (exactly 7 pawns for square and line kinds) or the rule check disagrees with the detector.

## Terms
- Side: the side the finding names. Relative rank counts from that side's back rank.
- Pieces: knights, bishops and rooks. Kings, queens and pawns do not count.
- Sparse endgame: 6 or fewer pawns in all, or no queens and each side with 2 or fewer pieces.
- Reach: a rook or queen of the side stands on the file or moves to it in one move.
- King reach: the fewest king moves, 4 at most, over empty squares no enemy piece attacks once the king leaves. The last square is empty or holds an enemy pawn, and no enemy piece attacks it after the king arrives.
- Entry square: the enemy half, empty or an enemy pawn, king reach 4 or less. It is on or next to an enemy pawn, or it is an enemy hole by pawns alone. That hole is on files c to f and the enemy's 3rd or 4th rank. An enemy pawn stands on an adjacent file, and none can still attack it.

## Rules, with an example and a counter-example
| Kind | Rule | Example | Counter-example |
|---|---|---|---|
| isolated | No own pawn on an adjacent file. | White d4, no White c or e pawn. | White d4 with a White pawn on c2. |
| doubled | Another own pawn on the same file. | White f2 and f3. | White f3 alone on the f-file. |
| passed | No enemy pawn ahead on the same or an adjacent file. | White e5, Black pawns only on a7 and b7. | White e5 with a Black pawn on f6. |
| backward | Not isolated. Every own pawn on an adjacent file stands further up. An enemy pawn attacks the square in front. | Black d6 with Black c5 and e5, and a White pawn on c4 attacks d5. | Black d6 with a Black pawn on c7 behind it. |
| open_file | No pawns on the file, and the side has reach. | e-file empty of pawns, White rook on e1. | d-file empty of pawns, no White rook or queen can get there. |
| half_open_file | No own pawn but an enemy pawn on the file, and the side has reach. | White rook c1, no White c-pawn, Black pawn c6. | No White c-pawn and a Black c6 pawn, White has no rook or queen. |
| hole | Not a sparse endgame. Files c to f, the side's 3rd or 4th rank. Empty or enemy-held. No own pawn on an adjacent file can still attack it, but one stands on an adjacent file. The enemy has a knight or a bishop of the square's colour. | White d3 with White pawns on c4 and e4, Black has a knight. | The same square with a White pawn on e2, which can still reach e3. |
| outpost | The side's 4th to 6th rank, no pawn on it. An own pawn defends it. No enemy pawn on an adjacent file can still attack it. The side has a knight or a bishop of the square's colour. The text adds "with its knight" or "with its bishop" when one stands there, and "on the rim" on the a and h files. | White d5 defended by e4, no Black c or e pawn behind d5, White has a knight. | The same square with a Black pawn on c7, which can still play c6. |
| diagonal | A bishop or queen on a diagonal of 4 or more squares with no own pawn on it. | White bishop b2, no White pawn on the a1-h8 diagonal. | White bishop c1 on the c1-h6 diagonal with a White pawn on d2. |
| route | A knight move to an empty square no enemy pawn attacks. The knight was 2 moves from an own outpost and is now 1. Rim outposts and outposts an own piece holds do not count. | White knight b1, White pawn e4 makes d5 an outpost, route b1-c3. | The same with a Black pawn on b4, which attacks c3. |
| lever | A pawn push, one or two squares, after which the pawn attacks an enemy pawn. Captures do not count. | White e3-e4 with a Black pawn on d5. | White e3 with a pawn on e4 in front of it. |
| king_route | No queen on the board. A king step to an empty square or an enemy pawn, where no enemy piece attacks the king. The step lowers king reach to an entry square by one. The text names the nearest such entry square, then the lowest. | White Ka1-a2 with a Black pawn on c5: b5 drops from 4 moves to 3. | The same with a Black queen on h8. |
| bishop_pair | Bishops on both square colours. | White bishops c1 and f1. | White bishops c1 and e3 after a promotion. |
| seventh | A rook on the side's 7th rank. The enemy king is on its 8th rank or an enemy pawn is on its 7th rank. | White rook d7, Black pawns on f7 and g7. | White rook d7, no Black pawn on the 7th, Black king on f6. |
| rook_file | A rook on a file with no own pawn. Open when no enemy pawn is on it, else half-open. | White rook e1, no pawn on the e-file. | White rook e1 with a White pawn on e4. |
| structure | Not when queens are off and either side has 2 or fewer pieces. Both sides' pawns fit the named pattern in `premove_chess.structures`. | Carlsbad: White d4 and e3, no c-pawn, against Black c6 and d5, no e-pawn. | IQP on d4 with a Black pawn on d5 in front of it. |

## Meaning heuristics (pass 2)
- Holes, outposts, open files, half-open files, diagonals and knight routes mean nothing in a sparse endgame.
- An outpost on the rim means nothing. An outpost means nothing when the side has no knight, unless its bishop already stands there.
- A hole means nothing when the enemy has no knight, unless an enemy piece already stands there.
- Pawn findings, levers, king routes, the bishop pair, rooks and structures are meaningful when correct.
- Unsure: 7 or 8 pawns in all for the kinds in the first line, or an outpost or hole that only a bishop can use.

## Audit and gate
- Shrish answers a 20% sample per kind, at least 3 per kind, plus every unsure label. Every third round the sample is 40%.
- Claude's label stays hidden in the portal until Shrish answers.
- Score: Cohen's kappa on the verdict, per kind and overall. Gate: overall 0.8 or more, no kind below 0.7.
- A kind that fails gets a full label by Shrish and a new rule here from the disagreements.
