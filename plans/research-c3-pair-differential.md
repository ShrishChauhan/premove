# Research plan: rule out the bigger story in contrasting pairs (cycle 3)

- Status: approved (cycle 3). Research loop, under the 2026-12-13 autonomy grant.
- Slot: after `research-c4-safe-reach.md`, which changes the same reach code. Follows the card's "next step (not built)".
- Update (cycle 4, 2026-12-14): Shrish's 18-pair audit is in. He matched Claude on 10 of 18 and marked 11 unclear, Claude 6. Claude's reading is too lenient, not too strict. Build on safe reach, and score the gate with a Shrish sample too.
- Owner of code: the build loop. This file is a plan only.

## Problem
- G5h round 1 and round 2 both fail the 85% gate at 24 of 30 clear (80%).
- Round 1: all 6 unclear pairs hold a bigger story on board A, such as a king attack or a pawn about to queen.
- Round 2: the quiet filter cut those from 6 to 3. Two new failures come from reach on board B. Reach ignores castling (pair 3) and an own piece that steps off the line (pair 18). One pair is two pawn endings (pair 28).
- The code label said 30 of 30 every round. It shares rules with the picker, so only the board reading catches gaps.

## Field and sources
- Medicine, differential diagnosis. Premature closure and diagnostic overshadowing: a clinician credits every sign to the first diagnosis and misses a second, bigger one (AHRQ PSNet primer, AAFP Lown Right Care 2023).
- The clinical fix is a diagnostic timeout: before closing, ask "what else could explain this?" Here the timeout asks "what else does board A say?"
- Chess side: a position is quiet when no single forcing move dominates. A large gap between the engine's first and second moves marks a tactical position.

## Design
1. One-story check, per board. Run the product engine at depth 12 with MultiPV 2. A board fails when the best move beats the second by 100 cp or more, or the best move is a check or a capture of a piece worth 3 or more.
2. Reach fixes, board B only:
   - Count castling as a king and rook move when it is legal.
   - Count an own blocker that can step off the line in one move. The blocked piece then reaches through it with one extra move.
3. No pawn endings. A board with no pieces besides kings and pawns fails.
4. Board reading rubric gets a timeout step. The reader first writes the biggest story on each board, then reads the concept. A pair is unclear when board A's biggest story is not the concept.
5. Everything else stays: pair rule, grades, quiet filter, seed handling. Use a new seed so the 30 pairs are fresh.

## Gate (fixed before any run)
- 26 of 30 pairs clear (87%) by the board reading with the timeout rubric.
- At least 3 finding kinds among the 30 pairs.
- Report the one-story check's drop count. If fewer than 100 quiet positions survive, stop and report before reading pairs.
- Shrish audits a sample of the 30 pairs (cycle 4 update). Claude must match him on 90% of it, as in label rounds.
- Pass: the pairs go to the session item plan. Fail: stop contrasting pairs offline, and report which story Shrish saw that the picker missed.

## Size
- About 200 changed lines in `premove_ml` plus tests. Reach changes touch one port only (Python), since the picker is offline.
- Engine run: 459 positions at depth 12, MultiPV 2, 2 engines. Minutes on the laptop.

## Risks
- The pool shrinks. 459 quiet positions may fall near 150, and file pairs may vanish. The gate's kind count catches this.
- A 100 cp gap is a guess. The card records the gap distribution so a later round can tune it.
- Devil's advocate: the board reading may be the problem, not the picker. Proof: the gate fails again with no board A story and no reach gap among the unclear pairs. Then the reader's standard needs Shrish's audit, not more filters.

## Sources
- Premature closure, AHRQ PSNet: https://psnet.ahrq.gov/node/42588/psn-pdf
- Diagnostic overshadowing, AAFP 2023: https://www.aafp.org/pubs/afp/issues/2023/0900/lown-right-care-diagnostic-overshadowing.pdf
- Contrasting cases meta-analysis (Alfieri, Nokes-Malach and Schunn 2013), from cycle 1.
