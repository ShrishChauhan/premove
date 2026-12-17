# Coaching Design and Curriculum

How the coach teaches: session mechanics, the Socratic layer, grounded explanations, positional ideas and endgames.

## Principles
- **Real games are the exam; the app is practice.** Progress counts only from real games.
- **No titled lessons in the main flow.** Concepts appear just in time, when the user's own games show they need them.
- **Train decisions, not just puzzles.** Puzzles always contain a tactic; real games do not.
- **Explain before drilling.** Memorizing lines without understanding fails (Chessable and Woodpecker experiences).
- **Guidance fades.** Worked examples help novices and get in the way later (expertise reversal effect).

## Session mechanics (see diagram 02)
- Entry: one tap from the cue notification; session precomputed overnight.
- Warm-up (1-2 min): a moment from the user's last real game.
- Core (5-6 min, 4-6 items): timed decision positions, "which move is the blunder", "anything here?" (sometimes nothing), one new idea in a block then mixed review, difficulty tuned to ~85% success.
- Story beat (1-2 min): master game moment in the same pawn structure, guess the next moves.
- Close (30 s): end on a solvable win, one line of real progress, one focus for the next real game.
- Rules: 30-90 s per item, alternate formats, a clock on every position, skip-to-answer allowed, "one more set" offered but never pushed.

## Socratic layer
- **Hint ladder** on wrong answers: (1) "What is your opponent threatening?" (2) highlight the key square (3) show the line with an engine-checked explanation.
- **"Why not my move?"**: the engine refutation is played on the board step by step; the coach asks "what does Black do now?" at each step.
- **Fast move on a critical position:** if correct, the user states the line they calculated and the engine checks it (right line = calculation credit; wrong line = lucky guess, train it). If wrong, penalize directly. Limit to 1-2 moves per game.
- Socratic questions are optional; users can skip straight to the answer.

## Grounded explanations (trust is non-negotiable)
- Engine is the source of truth. Code extracts structured facts: threats, hanging pieces, refutation line, eval change, feature tags.
- A small LLM only verbalizes those facts; a claim check verifies each statement before display.
- In quiet positions the coach says it is not sure instead of inventing a story.
- Explanations cached by (position, move); template fallback if the LLM is down.
- Evidence: Lichess blog on coaches inventing positions; ACT-Eval hallucination rates (see ml-plan.md).

## Time management
- Per move: time spent vs expected time (see think-time model), given clock remaining.
- Critical position: only one good move (the second best loses 10 points of win chance or more). Flexible position: several good moves (the second best loses under 2 points). Definitions in `docs/reference/glossary.md`.
- Obvious move: a critical move that is easy to see, for example a recapture. Rules in `docs/reference/glossary.md` (C5b).
- Track both slow-flexible moves and rushed-critical moves; blunder rate under time pressure (68M-game Lichess analysis shows blunders climb as the clock runs down).
- Training positions carry time budgets so the skill is practiced, not just measured.

## Positional ideas
**Detection** (python-chess, deterministic, no LLM):

| Family | Examples |
|---|---|
| Material imbalances | bishop pair, the exchange, two minors vs rook, opposite-colored bishops |
| Pawn structures | isolated queen's pawn, hanging pawns, Carlsbad, closed center |
| Piece quality | bad bishop, knight outposts, space advantage |

**Trigger:** mistakes cluster around a feature, or the feature recurs in the user's games. Ranked by points lost, like everything else.

**Trigger by slide (c8):** positional loss often comes as a slow slide: several quiet moves, none a mistake, that lose 10 points or more net. A slide counts as a positional moment. Show it by its moves and net loss. Name a concept only when a later gate passes, since detectors named 6 of 30 slides.

**Micro-lesson (~90 s inside a session):**
1. Spot it in your own position.
2. One principle + a short master-game example of the plan (the "template").
3. 2-3 plan-choice positions where both moves are safe but only one fits the structure; engine verifies.
4. Fading: later exposures drop the example.
5. Spaced review, then transfer check in real games.

Rationale: chess skill rests on recognizing position types and their plans (Chase and Simon; Gobet and Simon: masters hold ~50,000+ chunks plus templates with plan slots).

## Endgames
**Theoretical must-knows**, introduced proactively by rating band:

| Level | Endgames |
|---|---|
| Basic | K+Q vs K, K+R vs K mates |
| Pawn endings | opposition, key squares |
| Rook endings | Lucena, Philidor |
| Exceptions | opposite-colored bishop draws, wrong-colored bishop + rook pawn |

Taught by playing out against a perfect defender using the free Lichess 7-piece tablebase, then spaced repetition with a clock.

**Practical endgames:** if "winning positions converted" is low, drill from the user's own endgames ("you were up a pawn at move 40, finish it").

**Priority:** at ~1200-1800 missed tactics decide most games, so deep theory waits; basic mates and pawn endings come early.

## Worked examples (D23)
The first item of a tactics card new to the user is a worked example: the coach plays the stored line in 2 or 3 steps, then says what the detector found. The next item is the user's. Guidance fades, so the example is skipped above the rating where the idea is basic. The bands split the 1200-1800 range where missed tactics decide most games. Ratings are the median of the newest 20 games on the Lichess scale. Shrish approved these bands on Dec 16.

| Basic above | Cards |
|---|---|
| 1200 | mate in one, hanging piece |
| 1500 | fork, pin, mate in two, back-rank mate |
| 1800 | skewer, discovered attack, double check, trapped piece |

## Opening recommendations
- Classify middlegame structures; measure the user's accuracy and results per structure; map openings to the structures they usually produce.
- Checkmate patterns are only a secondary signal at casual levels.
- Only recommend a switch with strong evidence; frame it as a trial: suggest 2-3 openings, discuss, drill tactics from them, play 5-10 real games, judge on results, accuracy and comfort.

## Skill taxonomy (draft, ~30 skills)
- **Tactics (10):** hanging pieces, forks, pins, skewers, discovered attacks, back-rank, deflection/decoy, removing the defender, mating patterns, checking threats before moving.
- **Positional (10):** bad vs good bishop, outposts, open files, pawn breaks, isolated queen's pawn (both sides), hanging pawns, space, king safety, piece activity, trades (when to trade).
- **Endgames (6):** basic mates, opposition/key squares, rook endgame basics (Lucena/Philidor), opposite-colored bishops, converting extra material, king activity.
- **Decision and time (4):** time allocation, blunder check routine, calculation accuracy, conversion of winning positions.

## Concept library
- Every concept a user has met becomes a revisitable card ("12 ideas learned"): progress without a syllabus.
- The same concepts become public SEO pages (e.g. "Opposite-colored bishops: when is it a draw?").
- ~40-60 concepts written once: LLM drafts, every line verified by engine or tablebase, ideally reviewed by a strong player (BITS chess club).
- Use moves from historic games freely; write our own annotations (others' annotations are copyrighted).

## Sources
- Gobet and Simon 1996: https://www.Gwern.net/doc/psychology/chess/1996-gobet.pdf
- Expertise reversal effect: https://csed.substack.com/p/the-expertise-reversal-effect-2003
- Lichess 7-piece tablebase: https://lichess.org/blog/W3WeMyQAACQAdfAL/7-piece-syzygy-tablebases-are-complete
- Coaches inventing positions: https://lichess.org/@/baskervile/blog/why-a-chess-coach-shouldnt-be-allowed-to-invent-the-position/MUo90GyJ
- Blunders vs clock (68M games): https://lichess.org/forum/redirect/post/1SL2qHTI
- Marcus Buffett on improvement: https://buttondown.com/mbuffett/archive/thoughts-on-chess-improvement-after-gaining-600/
- Memorizing without understanding: https://zwischenzug.substack.com/p/memorizing-without-understanding
