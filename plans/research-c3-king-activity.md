# Research plan: king entry routes for endgames (cycle 3)

- Status: approved (cycle 3). Research loop, under the 2026-12-13 autonomy grant.
- Slot: after the concept-use plan, or in parallel as a stream B row. It touches no file the other two plans touch.
- Owner of code: the build loop. This file is a plan only.

## Problem
- G5e: the tighter hole rule drops 3 of 8 correct holes. One is an endgame king entry square. No detector covers king activity.
- Coaches name the king's route in endgames often ("the king walks to d5"). The coach cannot state it as a fact today.
- STS has a king activity theme (STS11, 100 positions). No current detector targets it.

## Field and sources
- Robotics, motion planning and reachability: the set of states a robot reaches in k steps without entering an unsafe region.
- For the king, the unsafe region is every square an enemy piece or pawn attacks. Reach is the fewest king moves through safe squares.
- This reuses the G5f reach idea (Botvinnik's Pioneer, Stilman's trajectories), now for the king.
- STS11 "Activity of the King" (Swaminathan and Corbit, 2010). The authors excluded endings with very few pieces, castling moves and king moves after a check.

## Design
1. `king_reach`: the fewest king moves to a target square through squares no enemy piece or pawn attacks. Cap 4. The target may hold an undefended enemy pawn. Cycle 4: use the `see` function from `research-c4-safe-reach.md` for this test.
2. Entry square: a square in the enemy half that touches an enemy pawn or an enemy hole, with king reach 4 or less.
3. Finding kind `king_route`: active only with queens off the board. A king move counts when it lowers king reach to an entry square by one.
4. Both ports, Python and TypeScript, with the shared fixtures, like reach in G5f.
5. Add `king_route` to the label guide and the independent rule check.

## Gate (fixed before any run)
- STS11 gain rule, as in G5f: the best move gains a `king_route` finding. Best rate 40% or more, and lift 3 or more over the other moves.
- Label check on the G5d folder: the endgame king entry hole from the G5e notes gets a `king_route` finding.
- Pass: `king_route` joins the coach's fact kinds in a later G row. Fail: keep `king_reach` as a function the coach can state ("the king reaches d5 in three moves"), like square reach.

## Size
- About 300 changed lines over both ports and tests. Split into two PRs if it passes 400: Python with the STS run first, then TypeScript.
- STS run: 100 positions, no engine search. Seconds.

## Risks
- STS11 includes positions with queens on. The queens-off rule may cover too few. The card reports how many STS11 positions qualify. Below 30, the gate also runs with the rule off and reports both.
- A rule that fires on every central king move may show lift only because best moves in STS11 are king moves. Lift compares against the other moves in the same positions, which limits this.
- Devil's advocate: king activity may depend on tempo and opposition, not reach. Proof: lift under 3. Then opposition and the rule of the square become a tablebase-backed plan instead.

## Sources
- STS v11 announcement: https://www.talkchess.com/forum/viewtopic.php?p=361780
- Trajectories: https://www.chessprogramming.org/Trajectory
- G5f reach results: `ml/model-cards/concepts.md`
