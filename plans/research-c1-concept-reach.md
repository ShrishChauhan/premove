# Plan: reach test for squares and files

- Status: approved 2026-12-13 (research cycle 1). Build order in `research-cycle-01-index.md`.
- Suggested session: G5f, after G5e merges. Branch `feat/concept-reach`.
- Field: game AI. Botvinnik's Pioneer project and Stilman's linguistic geometry plan with piece trajectories: the shortest route a piece takes to a square on the current board.

## Problem
- G5d: 17 of 30 holes and outposts are true but meaningless. The square is on the rim, in a pawn-sparse endgame, or no piece can use it.
- G5e rule 1 and 2 ask only "does the side own a knight or a same-coloured bishop". That piece may be six moves away.
- STS3: only 34% of knight best moves land on an outpost. Many best moves bring a knight one step closer to one.

## Idea
- A square concept matters when a piece of the side can reach it soon and stay there.
- Reach distance: breadth-first search over the piece's own moves on the current board. Own pieces block. Squares attacked by enemy pawns are forbidden as stops. Cap at 3 moves.
- This is plain code. No engine and no model. It runs in the browser in microseconds per square.

## Rules
1. Outpost and hole findings carry `reach`: the fewest moves for any knight or same-coloured bishop of the side. Report when `reach` is 2 or less.
2. Open and half-open files carry `reach` for rooks and queens. G5e's "one move" rule becomes `reach` of 1 or less.
3. New finding `route`: a move lowers the knight's reach to an own outpost from 2 or 3 to 1. This covers STS3 knight repositioning.
4. Optional, small: `lever`. A pawn move that attacks an enemy pawn (Kmoch). Test it on STS1 only. Drop it if lift stays under 2.

## Check (fixed before the run)
- Shared fixtures for Python and TypeScript, tests first, as in G5a and G5b.
- G5d label folder: of the 17 "not meaningful" holes and outposts, 12 or more drop. All "meaningful" ones stay.
- STS3 with `route` added to the outpost gain rule: best move rate 40% or more, lift 3 or more.
- Runtime: under 1 ms per position on the mid phone probe page.

## Size
- About 250 lines with tests across both languages. Split by language if over 400.

## Risks
- Reach ignores the opponent's replies. That is the point: it states a board fact, not a plan. The coach must say "can reach d5 in two moves", never "should go to d5".
