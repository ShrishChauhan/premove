# Plan: G5e, tighten the concept rules from the hand labels

- Status: proposed. Build after Shrish reads the G5d results.
- Session: G5e (Phase G). G5d hand labels are scored (`ml/model-cards/concepts.md`).
- Branch: `feat/concept-rules`

## Goal
- Stop holes, outposts, files and structure names that are true by rule but mean nothing, without losing the ones that matter.

## Rules (tests first, Python and TypeScript together)
1. Holes: the square is empty or holds an enemy piece. The enemy has a knight, or a bishop of the square's colour. The side kept a pawn on an adjacent file. Not in pawn-sparse endgames (6 or fewer pawns, or no queens and at most 2 pieces a side).
2. Outposts: the side has a knight, or a bishop of the square's colour. Squares on the a and h files get a `rim` flag, ranked last.
3. Open and half-open files: report only when a rook or queen of the side is on the file or reaches it in one move.
4. Structures: IQP needs no enemy d-pawn. Maroczy needs an enemy d-pawn on d6 or d7. No structure name when queens are off and each side has 2 or fewer pieces.
5. Diagonal detector (STS2 gap): a bishop or queen on a diagonal with no own pawn and at least 4 squares long.

## Check
- Rerun the G5d label folder: every finding Shrish or Claude marked not meaningful should drop. Every finding marked meaningful must stay. Report both counts.
- Rerun STS agreement. STS2 rate with the diagonal detector, gate unchanged.
- Fixtures shared by Python and TypeScript, as in G5a and G5b.

## Size
- About 300 lines with tests across both languages. Split Python and TypeScript if over 400.

## Self-review (docs/process/review-checklist.md)
1. Scope: G5 follow-up from labels. Pass. 2. Fixed decisions. Pass. 3. Dependencies: none. Pass.
4. License. Pass. 5. Security. Pass. 6. Tests first. Pass. 7. Done means: label and STS reruns. Pass.
8. Size: split if needed. Pass. 9. No speculative code. Pass. 10. Plain language. Pass. 11. Docs. Pass.
