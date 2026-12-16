# Plan: G6 concept relevance, part 1 (outposts)

- Status: built 2026-12-17. Gate fail in rounds 1, 2 and 3. Module and audits only. Self-reviewed. Build thread, no Cowork step.
- Row: G6 in `plans/phase-g-h-rows.md`. Deps: G5 (done).
- Branch `feat/g6-concept-relevance`. The row names `feat/concept-relevance`, but G5g used that name and its remote branch still exists. A new push there would need a force-push.
- Research read first: G5e, G5g, G5h round 3, G5j, G5l, G5m, `research-c5-explanation-combiner.md`, `ml/model-cards/concepts.md`, `docs/product/skill-tree-design.md`, `docs/product/coaching-and-curriculum.md`, `plans/d9-card-ladder.md`.

## What is shipped already
- Detectors in both ports (`premove_chess.concepts`, `packages/chess-core/src/concepts.ts`), tightened in G5e. Shrish's audits agree with the detector verdicts: G5d 154 findings, round 2 sample 40 of 40 (Dec 16).
- Every board-only relevance measure failed its gate: G5g probe (AUC 0.441), G5j use score (0.725), G5h pairs (11 of 30), G5m combiner (one miss per source). Concepts stay ungated as board facts.
- Concept cards: `concepts_for` picks cards from our theme detector, the item's move tags and its kind. Own-game items carry `move_analysis.tags` as `items.themes`. Middlegame cards today: open center and closed center only.
- Coach facts (`premove_chess.coach_facts`): no concept facts yet. The route is off until the LLM key is set, and no web UI calls it.
- The weakness profile is the browser report (`packages/chess-core/src/report-leak.ts`). It has no positional leak.

## The idea
The failed gates asked "does this concept matter on this board?" G6 asks a narrower question with the engine's own choice. A concept counts when the best move gains it, the played move does not, and the played move lost a mistake's worth of win chance. The engine picked the move. The detector names what it gains.

## Split
- Part 1 (this PR): outposts end to end. The contrast rule, the audit of 30 outpost mistakes, the move tag, the outposts strategy card and the coach fact.
- Part 2: pawn weaknesses the played move creates (isolated, doubled, backward) and rooks on open files, each with its own 30-item read first.
- Part 3: positional leaks in the weakness profile. It needs the TypeScript port of the contrast rule and the leak card copy.
- Each part fits under 400 lines. Part 1 alone holds the row's two Done checks.

## Contrast rule (part 1)
`missed_outpost(fen, best_line, played_uci)` in `premove_chess.concept_contrast`. It returns the outpost or None.
1. The best move is not the played move.
2. The best move puts a knight or bishop on an own outpost (`concepts.outposts` after the move, `piece` set, not `rim`). The outpost is new: the moving piece was not on it.
3. The played move puts no knight or bishop on an own outpost.
4. The first 4 plies of the best line hold no capture, check or promotion. Then no tactic is the bigger story.
- `concept_tags(fen, best_line, played_uci, classification)`: `["concept:outpost"]` for a mistake or blunder that the rule finds, else none.

## Audit (gate fixed before the run)
- Source: dump positions v2, 2026-11, shards read with DuckDB. Mover drop by `mover_drop` from the stored evals, mistake or worse (`MISTAKE_DROP`). Shuffled with seed 6.
- Engine: the product build in Node, depth 12, MultiPV 1, new game per search, 2 engines. The main checkout's `node_modules` stays read-only.
- Keep the first 30 positions where the rule fires. One per game.
- Claude reads each on the board, with the best line, the played move, the drop and the engine reply to the played move. Agree means: the outpost is true and is a real part of why the best move is better. Disagree means a bigger story: the played move hangs material, the reply wins by force, or the outpost piece is lost or useless.
- Gate: 24 of 30 agree (80%).
- Pass: ship the tag, the card and the coach fact. Fail: ship the module and audit only, record which story the rule missed.
- Shrish may spot-check later. The reads go in the Result section below.

## Audit round 1 result (2026-12-16, rule v1)
- Bucket 6, seed 6. 989 candidates, 30 rows. About 3 minutes with 2 engines.
- Claude's read: 13 of 30 agree. Gate fail.
- Misses by story: the played move hangs material or walks into a tactic (7), the best move rescues an attacked piece onto the outpost (4), endings where a passed pawn decides (4), prophylaxis against an invasion (2).
- Agree: rows 2, 4, 5, 6, 8, 10, 11, 15, 18, 24, 25, 26, 28. Disagree: 1, 3, 7, 9, 12, 13, 14, 16, 17, 19, 20, 21, 22, 23, 27, 29, 30.

## Rule v2 and audit round 2 (gate fixed before the run)
- Rule v2 adds three board checks, each with SEE from `concepts.see`:
  - No piece or pawn of the mover can be taken for a gain before the move.
  - None can be taken for a gain after the played move.
  - No ending: `few_pieces(board, either=True)` is false.
- On round 1, v2 keeps 12 rows. 11 of them were reads that agree. This is the development set, so it is no test.
- Round 2: a fresh sample. Bucket 7, seed 7, so no round 1 game repeats. Same engine and depth.
- Note: the first round 2 run found 26 rows from a 120,000-row pool. The pool rose to 300,000 before any row was read.
- Gate: 24 of 30 agree (80%), read the same way.
- Pass: ship v2 with the tag, the card and the coach fact. Fail: ship the module and both audits only.

## Build
1. Tests first: `packages/chess-core-py/tests/test_concept_contrast.py`. Hand-built boards: a quiet knight jump to an outpost, a played move that also takes an outpost, a capture in the best line, a rim outpost, a bishop outpost, the tag only for mistakes and blunders, an illegal move.
2. `packages/chess-core-py/src/premove_chess/concept_contrast.py`: the rule above.
3. Audit script `ml/src/premove_ml/outpost_audit.py` with a `--limit`. It writes rows to `ml/data/outpost-audit-v1` (gitignored). Its pure sampling helper gets a test in `ml/tests/test_outpost_audit.py`.
4. On pass:
   - `api/src/premove/games/router.py`: `_tags` adds the concept tags. The server computes them from the replayed position, the played move, the first line's PV and the stored grade.
   - `api/src/premove/concepts/match.py`: `TAG_CARDS["concept:outpost"] = "outposts"`.
   - New migration: seeds the `outposts` middlegame card, a principle card. It unlocks only through the tag, so only for a detected outpost.
   - `coach_facts.facts`: an `outpost` fact for a mistake or blunder, when both depths agree. Text: "The engine's best move Nd5 puts a knight on the outpost d5." Impact 2, like other positional facts. No reason word, no claim.
   - Tests: `api/tests/test_concepts_match.py`, `api/tests/test_games_analysis.py` or its upload test, `api/tests/test_concepts_routes.py` counts, `packages/chess-core-py/tests/test_coach_facts.py`.
5. Migration: merge origin/main right before adding it and again before the PR. One head.
6. The API schema does not change, so the client needs no regeneration. Checked with the export before the PR.

## Choices
- Old analyses keep their tags. Only new uploads get the outpost tag. No backfill in this PR.
- The card has no example position. Its summary states a principle, like the other middlegame cards.
- Precision before recall: rule 4 drops every best line with a capture, even a quiet recapture after the knight lands.

## Files
- New: `plans/g6-concept-relevance.md`, `packages/chess-core-py/src/premove_chess/concept_contrast.py`, its test, `ml/src/premove_ml/outpost_audit.py`, its test, one migration.
- Changed: `api/src/premove/games/router.py`, `api/src/premove/concepts/match.py`, `packages/chess-core-py/src/premove_chess/coach_facts.py`, the tests named above, `ARCHITECTURE.md`.
- Docs: `plans/phase-g-h-rows.md` (G6 row only), `ml/model-cards/concepts.md`, `docs/product/design-notes.md`, `docs/process/session-log.md`.

## Checks
- `uv run ruff format --check` and `uv run ruff check`: clean.
- `uv run mypy` in `api`, then `uv run mypy ml/src ml/tests packages/chess-core-py`: clean.
- `uv run pytest packages/chess-core-py/tests -q -p no:cacheprovider`: all pass.
- `uv run --package premove-ml pytest ml/tests/test_outpost_audit.py -q -p no:cacheprovider`: pass.
- Pure API tests: `test_concepts_match.py`. DB tests run in CI.
- `uv run --package premove-ml python -m premove_ml.outpost_audit --limit 30 ...`: 30 rows in under 10 minutes.
- CI green on the PR.

## Size
About 120 lines of rule code, 60 of audit script, 60 of wiring and migration, 200 of tests.

## Self-review (docs/process/review-checklist.md)
1. Scope: G6 part 1 only. Parts 2 and 3 are named, not built. Pass.
2. Fixed decisions: the engine picks the move, the detector names the concept, no LLM decides. Pass.
3. Dependencies: none. python-chess, DuckDB and the npm Stockfish build exist. Pass.
4. License: no engine or Lichess code copied. Dump positions are CC0. Pass.
5. Security: no new endpoint. The upload route keeps its auth. Tags come from the server replay. Pass.
6. Tests: named in build step 1, written before the rule. Pass.
7. Done means: each check has a command and a target. Pass.
8. Size: under 400 lines with the split. Pass.
9. No speculative code: outposts only. Other kinds wait for their reads. Pass.
10. Plain language: each rule is one sentence. Pass.
11. Docs: named above. Pass.

## Decisions for Shrish
- None before the build. The gate decides part 1.

## Result (2026-12-17)
- Round 2: 861 candidates, 30 rows, about 8 minutes with 2 engines. Claude's read: 18 of 30 agree (60%). Gate fail (24 needed).
- Agree: rows 1, 2, 3, 6, 9, 10, 11, 15, 16, 17, 18, 19, 20, 21, 22, 25, 29, 30. Disagree: 4, 5, 7, 8, 12, 13, 14, 23, 24, 26, 27, 28.
- Misses by story:
  - A tactic after the played move, not a hanging piece (4): rows 7, 14, 26, 27. SEE does not see forks, pins or diagonal hits.
  - Defence or prophylaxis (3): rows 4, 12, 28. The outpost square also covers an entry square, and covering it is the point.
  - Passed pawns decide with 3 pieces a side (3): rows 5, 13, 23. `few_pieces` with limit 2 lets them through.
  - Trades (2): rows 8, 24. The best line trades the outpost piece off at once.
- Rule v2 lifted the rate from 43% to 60%. Each miss kind needs a new signal, not a tighter board check.
- Decision from the gate: no move tag, no outposts card, no coach fact. `concept_contrast` stays for offline audits. Rows live in `ml/data/outpost-audit-v1` and `-v2` (gitignored).
- Shrish may spot-check either round. Each row holds the FEN, played move, best line and reply line.

## Decisions for Shrish (after the build)
- G6 Done is not met: no strategy card unlocks. Options:
  - A (recommended): a round 3 with two signals the misses point at: the outpost piece still stands on its square after the best line's 4 plies, and the reply to the played move holds no capture in 4 plies. Same 24 of 30 gate on a fresh sample. About an hour.
  - B: ship the outposts card and tag at 60% precision, labelled as a board fact, not a reason.
  - C: close outposts and try pawn weaknesses the played move creates. Pawn rules had no not-meaningful labels in G5d.
- Parts 2 and 3 (pawn weaknesses, rook files, the weakness profile) wait for this choice.

## Rule v3 and audit round 3 (gate fixed before the run, 2026-12-17)
- Round 3 runs option A. Branch `feat/g6-outpost-round3` from main after PR 238.
- Rule v3 adds two engine-line checks to v2:
  - The outpost piece still stands on its square after the best line's first 4 plies.
  - The reply line after the played move holds no capture in its first 4 plies.
- `missed_outpost` takes the reply line as a fourth argument. The audit passes the engine's reply line.
- Tests first: a piece that leaves the square in the best line, one that leaves after 4 plies, a capture in the reply line, one after 4 reply plies, an illegal reply move.
- Round 3: a fresh sample. Bucket 8, seed 8, so no round 1 or 2 game repeats. Same engine, depth 12, 2 engines, same pool of 300,000 rows.
- Read: Claude reads each row on the board, the same way as rounds 1 and 2. Each row gets agree or disagree and a reason.
- Gate: 24 of 30 agree (80%).
- Pass: restore the wiring from build step 4: the move tag, the `outposts` card and its mapping, and the coach fact. Split at about 400 code lines.
- Fail: record it, keep the rule offline, and recommend option C (pawn weaknesses the played move creates).
- Note: bucket 8 gave 17 rows from 855 candidates. Rule v3 drops far more. Bucket 9, seed 8, adds the first 13 rows, also fresh games. Rows 1 to 17 come from bucket 8, rows 18 to 30 from bucket 9. The gate stays 24 of 30.

## Round 3 result (2026-12-17, rule v3)
- Bucket 8: 855 candidates, 17 rows, about 6 minutes. Bucket 9: 13 rows. 2 engines, depth 12.
- Claude's read: 17 of 30 agree (57%). Gate fail (24 needed). Round 2 read 60% with v2.
- Rows 1 to 17 are `ml/data/outpost-audit-v3`, rows 18 to 30 are `ml/data/outpost-audit-v3b` (gitignored).

| Row | Read | Reason |
|---|---|---|
| 1 | agree | Nc5 retreats to a safe square, blocks the c-file and covers b3 and d3 |
| 2 | disagree | h6 weakens the king against f6. Black plays Nd4 next move in both lines |
| 3 | disagree | Kb4 walks into Qc4+ and Qa4 mate. No capture, so the reply check misses it |
| 4 | disagree | Nc5 closes the a3 queen's retreat for a trap. The best line holds 2 plies |
| 5 | agree | Nd6 hits c8 and f7 and backs the passed c-pawn. c6 pushes too early |
| 6 | agree | Ng6 hits the f8 rook and anchors the Qh5 attack |
| 7 | agree | Nf4 brings the rim knight back with a tempo on g6 and hits d5 |
| 8 | disagree | Bd4 stops ...d4 with a discovered check on the long diagonal. Prophylaxis |
| 9 | agree | Bd6 hits the c7 queen and cramps the back rank |
| 10 | disagree | Nc5 attacks the d3 rook and the e6 bishop at once. A double attack |
| 11 | agree | The attacked bishop picks f6, which locks h8 and f8. Bd2 is passive |
| 12 | agree | Nd5 takes f6 from the g4 knight and eyes c7 |
| 13 | agree | Nc5 covers d3 and e4, so Bd3 costs the bishop |
| 14 | disagree | A queen ending. King safety and checks decide. Both lines play Nd4 |
| 15 | agree | Ne5 blocks the e-file behind the e3 rook and cuts it from the queen |
| 16 | disagree | Ng4 leaves the f6 pin before Qe5. The pin is the story |
| 17 | agree | Nd4 sits in front of the backward d2 pawn and hits e2 and c2 |
| 18 | agree | Nc5 hits a6 and controls b7 and e6. Nd2 drifts |
| 19 | disagree | Nd4 threatens Ne2+ and a queen hunt. The best line holds 2 plies |
| 20 | agree | Nb4 hits the backward d3 pawn. Na5 goes to the rim |
| 21 | disagree | Be4 blocks the c2 bishop's diagonal to h7. Defence with few pieces |
| 22 | agree | Nd4 takes the hole in front of d2 with a tempo on the queen |
| 23 | disagree | g4 weakens the king against f5. White plays Nc5 next move anyway |
| 24 | disagree | A knight ending. Nc4 covers e5 against the rook and king entry |
| 25 | agree | Nd3 hits b2 and f2 from the hole. Bd7 hands White f6 |
| 26 | agree | Be3 keeps the White king in the centre and backs Qh4 |
| 27 | disagree | Nf5 covers g7, h6 and d6 against Qf6 and Ne4. King defence |
| 28 | disagree | h6 walks into Bg6+ and Qf4+. The first capture is at ply 5 |
| 29 | agree | Nd5 centralizes with Be3 and Nc7 threats. Qb1 wastes time |
| 30 | agree | Nd4 hits b3 and f3. Nb4 wanders and must come back |

- Misses by story:
  - Tactics (5): rows 3, 4, 10, 19, 28. Checks and mates without a capture pass the reply check. A 2-ply best line passes the stay check.
  - Defence or prophylaxis (4): rows 8, 16, 21, 27.
  - The played move weakens the king and the outpost move follows anyway (2): rows 2, 23.
  - Endings with queens or one rook, where king safety or entry squares decide (2): rows 14, 24.
- The two v3 checks removed trades and quick captures, but the tactics and defence stories remain. Each needs a move-by-move reading the board checks cannot give.
- Decision from the gate: no move tag, no outposts card, no coach fact. Rule v3 stays offline.
- Recommendation: option C. Drop outposts and read pawn weaknesses the played move creates (isolated, doubled, backward). Rows 2 and 23 show that story already.
