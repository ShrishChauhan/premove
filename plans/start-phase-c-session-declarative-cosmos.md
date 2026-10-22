# Plan: Session C6a, report cards

- Status: approved
- Session: C6a
- Task: Report math. Five card data objects from move facts, biggest-leak choice and its solvable position, `buildReport`, golden report for a fixture user
- Branch: feat/report-cards
- Date: 2026-10-22

## Context
- C6 (PR #26) built `moveFacts`, `MIN_SAMPLE = 20`, `rate` and `criticalityRates`. ADR 0012 "Follow-up (C6)" passed all six card rates on two-pass lines. The report keeps two-pass lines as they are.
- The journey (section 3) fixes five cards: style, clock, you think vs your data, biggest leak with a position to solve, share card. Every claim carries its sample ("based on 50 games").
- C6a builds the data only. No UI, no copy text. C7 builds the self-rating taps. C8 builds the cards.
- Analysis jobs start at the middlegame. So no fact has phase `opening`, and the cards never claim anything about openings.

## Goal
- `buildReport(input)` in `packages/chess-core` turns games and move analyses into one `Report` with five card objects.
- Every claim is a `Rate` (count, total, share only at 20 or more) or a count with its games.
- A golden report for `thibault` (the 50-game fixture) matches `fixtures/golden-report.json`.

## Design (plain language)

### Input and the report sample
```ts
type ReportInput = {
  username: string;
  games: Game[];               // parsed games, any order
  analyses: AnalyzedMove[];    // done moves. Partial reports pass fewer
  selfRating?: SelfRating;     // the 3 taps. Optional
};
```
- `buildReport` finds the user color (`userColor`), lists jobs (`analysisJobs`), joins each job to its analysis by game id and ply, and calls `moveFacts`. Jobs without an analysis are left out. So the same function serves the partial report after 20 games.
- `report.sample`: games with at least one analyzed move, positions, engine moves, Lichess-eval moves. The UI shows "based on N games" from this.
- An "error" in the cards is an inaccuracy or worse, as in `moveFacts`.

### Card 1: style (`StyleCard`)
- `centers`: for open, closed and mixed centers, the error `Rate` among positions with that center.
- `criticalShare`: from `criticalityRates` (sharp vs quiet games).
- Why positions and not game scores: 50 games split by center rarely give 20 games per bucket. Positions reach `MIN_SAMPLE` easily.

### Card 2: clock (`ClockCard`)
- `rushedCritical`, `slowFlexible`: from `criticalityRates`.
- `blundersLowClock`: blunders among moves with under 30 s left. `blundersWithTime`: blunders among moves with 30 s or more. The pair shows whether time trouble costs the user.
- Games without clocks leave every clock denominator.

### Card 3: you think vs your data (`PerceptionCard`)
- `areas`: one error `Rate` per area (see decision 1). Data strongest and weakest are the lowest and highest rates among areas with enough data. Fewer than 2 such areas: no data pick.
- `frequency`: distinct play days (UTC) over the span of all input games, as days per week, plus its bucket (decision 1, question 3). Sample: games and span days.
- Review change 1: `MIN_FREQUENCY_DAYS = 14`. When the games span fewer days, `frequency` is "not enough data" (`enough: false`, no days per week, no bucket) and Q3 gets no `match`.
- `answers`: the self-rating, copied as given. `match` per question: true, false, or undefined when either side is missing.

### Card 4: biggest leak (`LeakCard`)
- A leak is a habit that a tag can count on error moves (decision 2 lists them).
- Cost of a leak: the sum of the win-chance drops of its moves. A missed mate counts at least `MISTAKE_DROP` (10), because win chance makes a lost mate look small (issues log, C5).
- A leak qualifies with at least `MIN_LEAK_MOVES = 3` moves in at least 2 games. One bad game is not a habit.
- `candidates`: every qualifying leak, sorted by cost, then moves, then a fixed id order. `leak` is the first, or undefined.
- Each leak carries `cost`, `moves`, `games` and `positions` (the total it rests on), so the card states "7 moves in 5 games, out of 1,408".
- Review change 2: leaks can share moves (a blunder under 30 s that hangs a piece counts in two leaks). The `LeakCard` TSDoc and the glossary say so: never add leak costs together.

### Biggest-leak position (`LeakPosition`)
- Pick from the leak's moves that have engine lines (Lichess-eval moves have no best move to solve).
- Skip `forced` positions. Prefer `critical` (one good move, so one clear answer). Then the largest drop. Then the earliest game in input order, then the lowest ply.
- Shape: `gameId`, `ply`, `fen`, `color` to move, `solution` (best line UCI), `played` (UCI), `drop`, `criticality`.
- No position qualifies: `position` is undefined. C8 then shows the card without a board.

### Card 5: share (`ShareCard`)
- `username`, games, positions, and the biggest leak id, cost and moves. No text. C8 draws the PNG.

### Files and size
- `src/report-cards.ts`: style, clock and perception card builders, from `MoveFacts[]` (and games for frequency).
- `src/report-leak.ts`: leak counting, `MIN_LEAK_MOVES`, the position choice.
- `src/report.ts`: `ReportInput`, `Report`, `buildReport`, the share card.
- Card builders take `MoveFacts[]`, so unit tests use short hand-written facts. Only `buildReport` needs games and analyses.

### Golden report
- Fixture user `thibault` (decision 3). Lichess-eval moves come from the fixture. Every other job gets the pool's one-pass search: MultiPV 2 at 50,000 nodes before the move, MultiPV 1 after the move when the played move is not a line (same steps as `analyzeMove` in `web/lib/engine/pool.ts`). `ucinewgame` before each search, so the lines repeat.
- A generator writes `fixtures/golden-analyses.json` (about 250 KB, under the 500 KB limit). It runs only with `GOLDEN_ANALYZE=1`. It talks UCI to `node_modules/stockfish` 19.0.1 lite single in Node, as the `move-tags.json` lines were made.
- The golden test runs `buildReport` on the fixture games and analyses with a fixed self-rating, and compares with `fixtures/golden-report.json`.
- Review change 3: `fixtures/README.md` says the golden tests the report math, not engine noise. Its lines come from a fresh hash per search, the pool's from a warm hash (ADR 0012).
- The golden JSON is a snapshot, so it is checked by hand and by independent assertions (Tests). The note in `fixtures/README.md` records the hand checks.

## Steps (in order, with file paths)
1. `git switch main`, `git pull`, `git switch -c feat/report-cards`. PR #26 must be merged first.
2. Tests first: write `src/report-cards.test.ts` and `src/report-leak.test.ts` with hand-written facts (a small `fact()` builder in `src/test-fixtures.ts`). Run `npm test -w @premove/chess-core`. They fail.
3. Write `src/report-cards.ts` and `src/report-leak.ts` until those tests pass.
4. Write `src/report.test.ts` (join, partial input, sample counts, share card) and then `src/report.ts`.
5. Write `src/golden-analyses.test.ts` (the gated generator). Run it once: `GOLDEN_ANALYZE=1 npx vitest run golden-analyses` in `packages/chess-core`. Check the file size.
6. Write the golden test in `src/report.test.ts`. First run prints the report. Check it by hand (Tests list). Save it as `fixtures/golden-report.json`. Run again: it passes.
7. Export the new functions, constants and types in `src/index.ts`.
8. Docs (see Docs).
9. `npm run typecheck -w @premove/chess-core`, `npm run lint -w @premove/chess-core`, `npm run format:check -w @premove/chess-core`, `uvx pre-commit run --all-files`.
10. Commit, push `feat/report-cards`, open the PR, confirm CI is green, run /handoff.

## Files to create or change
- Create: `packages/chess-core/src/report-cards{,.test}.ts`, `src/report-leak{,.test}.ts`, `src/report{,.test}.ts`, `src/golden-analyses.test.ts`, `fixtures/golden-analyses.json`, `fixtures/golden-report.json`.
- Change: `src/index.ts`, `src/test-fixtures.ts` (`fact()` builder, golden readers), `packages/chess-core/README.md`, `fixtures/README.md`.
- Docs: `docs/reference/glossary.md`, `docs/product/phase-c-decisions.md`, `docs/product/design-notes.md`, `docs/process/session-log.md`.
- Hand-written estimate: source about 230 lines, tests about 220, generator about 80. About 530 lines plus docs. Over 400. Split rule: if the source and unit tests pass 400 lines, the generator and golden move to a follow-up branch `feat/report-golden`. Shrish decides (decision 5).

## Tests (written first for chess logic)
- `report-cards.test.ts`
  - Style: 20 open positions with 4 errors give share 0.2. 19 closed positions give `enough: false` and no share.
  - Style: `criticalShare` equals `criticalityRates` on the same facts.
  - Clock: blunders under 30 s and with 30 s or more split by `clockBucket`. Facts without a clock leave both denominators.
  - Perception: area rates. Data strongest and weakest skip areas under 20. One area with enough data gives no pick.
  - Perception: frequency from `createdAt`. 10 games on 4 distinct UTC days over 14 days give 2 days per week. Two games on one day count once.
  - Perception: `match` true, false and undefined (no answer, or no data pick).
  - Perception: games spanning 13 days give frequency `enough: false` and no Q3 `match`. 14 days give a bucket.
- `report-leak.test.ts`
  - Cost sums drops. A missed mate with drop 3 counts 10.
  - Good moves never count, even with `rushed-critical`.
  - 3 moves in 1 game do not qualify. 3 moves in 2 games do.
  - Sort: cost, then moves, then id order. Equal costs give a stable order.
  - Position: prefers critical over a larger drop on a normal position. Skips forced and Lichess-eval moves. Ties go to the earlier game, then the lower ply. No line: undefined.
- `report.test.ts`
  - `buildReport` joins analyses by game id and ply. A job without an analysis leaves the report. Games where the user did not play are skipped.
  - Sample counts engine and Lichess moves apart.
  - Share card copies the leak id, cost and moves.
  - Golden: `thibault` matches `fixtures/golden-report.json`.
  - Golden independent checks: positions equal the analyzed jobs count. The leak position `solution` is legal in its `fen` (chess.js). `played` equals the game's move at that ply. Each rate with `enough` has `total >= 20`.

## Done means (each check has a command and its expected result)
- `npm test -w @premove/chess-core`: all pass, about 153 + 25 tests.
- `npm run typecheck -w @premove/chess-core`, `lint`, `format:check`: exit 0.
- `npm test -w web` and `npm run typecheck -w web`: exit 0 (index exports change).
- `uvx pre-commit run --all-files`: pass. The golden files stay under 500 KB.
- Without `GOLDEN_ANALYZE`, the generator test is skipped, so CI needs no engine.

## Docs (what this change updates: docstrings, reference, how-to, ADR, README, glossary)
- TSDoc on every export. Card types state what each count and total mean.
- `packages/chess-core/README.md`: the report modules and `buildReport`.
- `fixtures/README.md`: the two golden files, how to regenerate, and the hand checks.
- `docs/reference/glossary.md`: leak ids, self-rating, area, `MIN_LEAK_MOVES`.
- `docs/product/phase-c-decisions.md`: a C6a result line. `design-notes.md`: the decisions below.
- No ADR. Card math is a product rule, not an architecture choice.

## Decisions taken (build prompt, 2026-10-22)
- 1: the proposed 3 questions with the 4 area options. 2 A, 3 A, 4 A, 5 A.

## Decisions for Shrish (plain language: options, recommendation, why)
1. The 3 self-rating questions (C7 asks them while the games analyze).
   - Q1 "What is your strongest area?" and Q2 "What is your weakest area?". Same 4 options: Middlegames, Endgames, Sharp positions (one good move), Time pressure (under 30 s). Each maps to one error rate the report already counts: middlegame phase, endgame phase, critical positions, under-30s bucket.
   - Q3 "How often do you play?". Options: Most days (4 or more play days a week), A few days a week (1.5 to 4), Once a week or less (under 1.5). Data: distinct play days per week from the game dates.
   - Recommendation: these. Each answer has a data side, so the card can say "you said X, your games say Y, based on N moves".
   - Alternative: yes or no questions ("Do you rush sharp positions?"). They map to single rates, but they need a cut-off for "yes" that we would invent.
   - Known bias: sharp positions have a higher error rate for everyone. Data weakest will often be "Sharp positions". The card shows all four rates, so the user sees the evidence. C8 copy must not overclaim.
2. Leak list for v1, all from existing tags, error moves only:
   - `hangs-piece`, `missed-capture` (motifs), `rushed-critical` (fast on a critical position), `time-trouble` (errors under 30 s), `missed-mate`.
   - Recommendation: these 5. Endgame errors are left out. They are an area, not a habit, and card 3 covers them.
3. Golden fixture user.
   - A (recommended): `thibault` from `lichess-50.ndjson`, with committed engine analyses. Real data covers both eval sources and real leaks. The generator makes it repeatable.
   - B: a synthetic user written by hand. Fully hand-checked, but it tests nothing the unit tests do not.
4. `MIN_LEAK_MOVES = 3` in at least 2 games. Recommendation: yes. Lower lets one bad game become "your biggest leak".
5. Size. Recommendation: one PR if the total stays under about 550 lines. Otherwise split the golden into `feat/report-golden`.

## Risks and things out of scope
- Running stockfish in Node may need a small UCI wrapper with stdin. If the package does not run in Node, fall back: make the golden from Lichess-eval moves only and say so in the PR. Then the position check uses a hand-written analysis.
- The golden is a snapshot. A tag change in a later session changes it. The fixtures README says how to regenerate and recheck.
- Hash noise (ADR 0012) does not touch the golden: the analyses are committed, and the generator sends `ucinewgame` each search.
- Play days use UTC. A user near midnight can get one day split in two. Fine for a weekly rate.
- Out of scope: UI, copy text, the share PNG, the self-rating screen, IndexedDB storage, Python port, any pool change, a slow-on-obvious tag (design notes mention it, no tag exists yet).

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- None. The generator uses `stockfish` 19.0.1, already in the workspace, and only on a gated local run.

## Review (Cowork, 2026-10-22)
Verdict: approve with changes.

Checked: one `buildReport` serves the partial and the full report. Every claim is a `Rate` or a count with its sample. Card builders take `MoveFacts[]`, so unit tests stay small and hand-checked. The leak rule (3 moves in 2 games) stops one bad game from becoming a habit. The leak position prefers a critical position, so the puzzle has one clear answer, and it skips forced and Lichess-eval moves. The golden generator sends `ucinewgame` before each search, so the committed analyses repeat, and CI needs no engine.

Required changes:
1. Frequency needs a minimum span. Active players can play 50 games in 1 to 3 days, and "play days per week" over 2 days means nothing. Add `MIN_FREQUENCY_DAYS = 14`. When the input games span fewer days, `frequency` is "not enough data" and Q3 gets no `match`. Add a test for it.
2. Leaks can share moves (a blunder under 30 s that hangs a piece counts in two leaks). That is fine, but say so in the `LeakCard` TSDoc and the glossary, so nobody adds leak costs together.
3. The golden generator's lines come from a fresh hash per search, the pool's from a warm hash (ADR 0012). Write one line in `fixtures/README.md` that the golden tests the report math, not engine noise.

Decisions: accept 2 A, 3 A, 4 A, 5 A. Decision 1 is Shrish's. He answers in the build prompt.

Notes:
- Decision 1 bias: sharp positions and time pressure have higher error rates for every player, so "data weakest" will often be one of them. Showing all four rates (as planned) is the honest v1. A per-area baseline from many players can come with the Phase E models.
