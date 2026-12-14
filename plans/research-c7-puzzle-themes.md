# Research plan: Lichess puzzle themes as labels (cycle 7)

- Status: approved (cycle 7, extra run on 2026-12-14). Research loop, under the 2026-12-13 autonomy grant. Shrish asked for this check.
- Slot: in parallel with combiner PR 1 (`research-c5-explanation-combiner.md`). It needs no engine and no new data.
- Owner of code: the build loop. This file is a plan only.

## Question
Are Lichess puzzle themes (CC0, tagged per position) good free labels for our concepts and reasons?

## What the data shows (DuckDB count on 2026-12-14, `ml/data/puzzles/puzzles.parquet`)
- 6,157,341 puzzles, 73 themes.
- Most themes are tactics or mates: fork 788,760, pin 369,437, discovered attack 311,174, deflection 266,651, hanging piece 224,023, skewer 136,176, back-rank mate 208,093, and about 20 named mates.
- Phase and length tags: middlegame, endgame, short, long and similar. They carry no reason.
- A few are strategic or close to it:
  - kingside attack 538,447, queenside attack 93,384, exposed king 185,240
  - advanced pawn 382,793, promotion 148,209
  - defensive move 371,388, quiet move 257,722
  - trapped piece 67,547, zugzwang 64,450
- No theme covers holes, outposts, open or half-open files, or isolated, backward and doubled pawns.
- How tags are made: Lichess's puzzle generator tags themes by program. Players vote on the other themes after solving. So the labels are a mix of program rules and player votes.

## Verdict
- Good labels for tactics, king safety and passed pawns. No labels for our positional concepts.
- So puzzle themes do not help the finding model (PR 1). They help in three other places.

## Uses
1. Second key for tactic facts. The fact graph's two-key rule asks for a check that shares no code with the builder. Our fork, pin, skewer, discovered, hanging and overloaded facts can be checked against the puzzle themes on the same solution move.
2. Move labels for the combiner's step 1 ("is it a tactic?") and its "threat stopped" kind. Defensive move maps to threat stopped (G5). Quiet move marks a non-forcing best move.
3. King-safety and passed-pawn priors: kingside attack, exposed king, advanced pawn and promotion map to the combiner's dynamic class (G6).

## Map to our tags

| Puzzle theme | Our tag |
|---|---|
| fork, pin, skewer, discoveredAttack, hangingPiece | relation facts of the same name |
| capturingDefender, deflection, attraction, overloading via deflection | overloaded, or "tactic" when no fact matches |
| mate, mateInN, named mates, backRankMate | mate |
| kingsideAttack, queensideAttack, exposedKing | king safety (dynamic) |
| advancedPawn, promotion, underPromotion | passed pawn (dynamic when on the 6th or 7th rank) |
| defensiveMove | threat stopped (G5) |
| quietMove | quiet best move. No forcing reason |
| trappedPiece, zugzwang | no tag yet. Log as gaps |

## Design
1. Sample 2,000 puzzles, stratified by rating band and theme, from the existing parquet. DuckDB only.
2. Play the first solution move. Run our relation facts on it, with no engine and the board only.
3. Agreement per theme: share of puzzles with the theme where our fact fires, and share without it where our fact fires.
4. Disagreements: Claude reads 50 per theme kind. Who is wrong, the theme or our fact?
5. Save the mapped labels as a training set for the combiner's tactic and king-safety candidates.

## Gate (fixed before any run)
- Fork, pin and skewer facts agree with their theme on 80% or more of tagged puzzles, and fire on 10% or less of untagged ones.
- Of 50 read disagreements per kind, at least 30 have a clear verdict. Report how many blame the theme and how many blame our fact.
- Pass: puzzle themes become the second key for tactic facts in the fact graph, and the mapped labels join the combiner's training data.
- Fail: report the misses. If our facts are wrong, each fact kind gets its own fix plan. If the themes are wrong, drop them as labels.

## Size
- About 200 lines: sampler, fact run, agreement table, read sheet and card section. No engine. Minutes on the laptop.

## Risks
- A theme tags the whole solution, not only the first move. Count a match on any move of the solution, and report first-move matches apart.
- Player votes add noise to non-program themes. Keep the puzzle's popularity and play count, and report agreement on puzzles with 1,000 or more plays apart.
- Puzzles are tactical by selection. Labels from them over-weight tactics. The combiner weights them down, or uses them for tactic kinds only.

## Sources
- Lichess database, puzzles (CC0): https://database.lichess.org/#puzzles
- Lichess blog, new puzzles and themes: https://lichess.org/@/lichess/blog/new-puzzles-are-here/X-S6gRUA
- Theme votes, forum: https://lichess.org/forum/general-chess-discussion/how-are-these-themes-given-to-puzzles
