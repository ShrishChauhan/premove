# Research plan: safe reach (cycle 4)

- Status: approved (cycle 4, extra run on 2026-12-14). Research loop, under the 2026-12-13 autonomy grant.
- Slot: top of the queue. Build it before `research-c3-pair-differential.md`, which changes the same reach code.
- Owner of code: the build loop. This file is a plan only.

## Problem
- Shrish's round 1 pair sample (PR 193): he matched Claude on 10 of 18. He marked 11 pairs unclear, Claude marked 6.
- His main finding: reach counts a piece that arrives only to be lost. Pair 27: a queen takes a2, a rook takes the queen back. Reach says 1.
- Cause in code: `_piece_reach` checks route stops only against enemy pawns. The last square is never checked. It may hold an enemy piece, and any defence is ignored.
- The pair picker grades board A as "matters" on reach 2 or less. So a losing capture makes a weak pawn, hole or outpost look playable.
- Reach is also in product rules: usable files (reach 1) and knight routes (reach 2 to 1). Both ports export them.

## Field and sources
- Engine practice: static exchange evaluation (SEE). It plays out all captures on one square, cheapest piece first, with x-rays. The result says whether a capture or a placement loses material. Chessprogramming wiki, SEE and the swap algorithm.
- Engine practice: safe mobility. Some engines count only squares where a piece is not en prise. Stockfish's old outpost term asked for a pawn-protected square no enemy pawn can attack (Chessprogramming, Mobility).
- Ecology: landscape of fear. Prey pick routes by travel cost plus predation risk, not distance alone (Gallagher et al. 2017, puma study 2021). Reach today prices only pawn risk. Safe reach prices all capture risk.
- Compilers: may versus must analysis. Reach is a "may arrive" fact. A coach needs "can arrive and stay". This framing gives the test names.
- Inversion: which reach would a strong player never say? "Your queen can reach a2" when a rook takes it. Every such case becomes a unit test.

## Ideas scored

| # | Idea | Field | Channel | Rel | Imp | Fit | Eff | Score | Fate |
|---|---|---|---|---|---|---|---|---|---|
| 1 | SEE on arrival: the piece must not lose material on the target square | Engine practice | Failure mining | 5 | 5 | 5 | 2 | 13 | this plan |
| 2 | SEE-safe route stops, not only pawn-safe | Ecology (landscape of fear) | Distant field | 5 | 4 | 5 | 2 | 12 | this plan |
| 3 | Engine route check: eval after the route, opponent passing | Engine is source of truth | Adjacent | 4 | 4 | 3 | 3 | 8 | this plan, offline calibration only |
| 4 | Unit cases from "what a strong player never says" | Inversion | Inversion | 4 | 3 | 5 | 1 | 11 | this plan, tests first |
| 5 | Tempo race: own reach against the enemy's reach to cover the square | Robotics (pursuit and evasion) | Distant field | 4 | 4 | 4 | 3 | 9 | deferred: after the gate |
| 6 | Risk-weighted reach: unsafe stops cost 2 moves, not forbidden | Ecology | Distant field | 3 | 3 | 5 | 2 | 9 | rejected: a cost blurs "can reach in 2" for the coach text |
| 7 | Maia-2 likelihood that a human plays the route's first move | Human modelling | Adjacent | 3 | 3 | 4 | 4 | 6 | deferred: a separate question (would they find it) |
| 8 | Square control count (attackers minus defenders) instead of SEE | Nimzowitsch, control | Practitioner | 3 | 2 | 5 | 1 | 9 | rejected: wrong on Q x pawn with one rook defender |
| 9 | Hold test: can the enemy trade a cheaper piece for the arrival piece next move | Military (key terrain) | Distant field | 3 | 3 | 5 | 2 | 9 | folded: SEE covers it |

- Score = rel + imp + fit - eff. Effort is 1 to 5, higher is more work.

## Design
1. Tests first. Fixtures from the inversion list: pair 27 (queen takes a defended pawn), a knight on an outpost a bishop can take for free, a rook arriving on a file square attacked by a minor, and a stop square hit by a defended knight. Plus controls where reach must stay: a defended arrival, an equal trade (SEE 0), a pawn won outright.
2. Add `see(board, square, color)` to `premove_chess.concepts`. Swap algorithm with x-rays, values 1, 3, 3, 5, 9, king last. The king never captures into an attacked square. Pins are ignored and the docstring says so.
3. Safe arrival. After the route, the piece stands on the target, the opponent to move.
   - Target holds an enemy piece: the capture's swap value must be 0 or more.
   - Target is empty: the enemy's best capture on it must gain nothing, so SEE for the enemy is 0 or less.
4. Safe stops. Each route stop gets the same empty-square test, in place of the pawn-only test. The board updates as the piece moves: its old square is empty.
5. Return both numbers: `reach` (today's rule) and `safe_reach`. The picker and the checks switch to `safe_reach`. Keep `reach` for the A/B count on the card.
6. Engine route check, offline calibration only. For each sampled finding, play the route with the opponent passing, then evaluate at depth 12. Compare with the start position, same side to move. A drop of 150 cp or more counts as unsafe. The free tempo inflates the arrival eval, so a lost piece still shows clearly.
7. Ports. PR 1: Python only, offline checks. PR 2: TypeScript port for usable files and knight routes, only if the gate passes. Shared fixtures keep the ports equal.

## Gate (fixed before any run)
1. Shrish's 18 pairs: safe reach regrades pair 27 and every other pair whose A board hangs the arriving piece. Report how many of his 11 unclear pairs change grade.
2. No over-pruning: of the pairs both Shrish and Claude marked clear, at least 90% keep their grade.
3. Calibration: on 200 sampled reach findings from the 2891 dump positions, SEE-safe agrees with the engine route check on 85% or more. Report the confusion table.
4. G5f checks stay: STS3 with routes passes as before. The G5d label check adds at most 1 new meaningful drop.
- Pass: queue PR 2 (TS port), then the pair differential plan builds on safe reach. Fail on 3: report which case SEE misses (pins, overloads), and keep safe reach offline only.

## Size
- PR 1: about 250 changed lines. `concepts.py` SEE and safe reach, tests, picker switch, calibration script, card section.
- PR 2: about 150 lines. TS port and shared fixtures.
- Engine run: 400 evals at depth 12 for calibration. Minutes on the laptop, 2 workers.

## Risks
- SEE ignores pins, overloaded defenders and mate threats. The calibration measures how often this matters.
- Safe reach may drop correct findings, like a hole an enemy knight can occupy after one trade. Gate 2 and gate 4 catch this.
- Devil's advocate: Shrish's 11 unclear pairs may fail for other reasons (bigger stories, missed routes like pair 2). Proof: safe reach regrades fewer than 3 of the 11. Then the pair item needs the one-story check more than safe reach.

## Sources
- Static Exchange Evaluation: https://www.chessprogramming.org/Static_Exchange_Evaluation
- SEE swap algorithm: https://chessprogrammingwiki.netlify.app/see__the_swap_algorithm
- Mobility and safe mobility: https://www.chessprogramming.org/Mobility
- Gallagher et al. 2017, energy landscapes and the landscape of fear (TREE): https://cronfa.swansea.ac.uk/Record/cronfa31719/Download/0031719-21022017150356.pdf
- Puma movement under terrain and risk costs: https://pmc.ncbi.nlm.nih.gov/articles/PMC7865164
