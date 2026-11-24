# D5 part 2: session player logic (pure TypeScript)

- Status: approved with changes (Cowork, 2026-11-24). Required changes applied
- Session: D5 part 2 of 4
- Task: Pure logic for the session player, per the part 2 row and "Player rules" in plans/refactored-frolicking-alpaca-of-1cc26f8c-2e47-4ca3-8ded-989dc46a263a.md, with its three Cowork notes for part 2
- Branch: feat/session-player-logic
- Date: 2026-11-24

## Context (pickup summary)
- Stopped at: D5 part 1 merged as #84 (`06740d9` on main). Start, attempts and complete routes exist. `skipped` flag and one attempt per item are in the schema.
- Open problems: the issues log has 4 open D5 part 1 lines for Cowork. No failing tests.
- New open problem to log: `_rated_attempts` reads every rated attempt of the user to find first attempts.
- Next step: part 2, pure functions in `web/lib/session/` with tests first. No engine calls, no UI, no API change.

## Goal
- Every rule the player needs is a pure, tested function. Part 3 feeds them engine results and wires them to the board.
- No function in this part starts an engine. Each one takes `Line[]` results (the existing `Line` type: `uci`, White-view `eval`, `pv`) as input.
- Apply the three Cowork notes:
  1. No null-move threat search when the side to move is in check. Hint 1 falls to the next template.
  2. Each "why" distractor is checked false against all of this position's facts, not only the best line.
  3. A which-blunder item is dropped when the played move is among the engine's top 2 at the deeper search.

## Design (one file per concern, each with a `.test.ts` beside it)

All files sit in `web/lib/session/`. They import `Chess` from `chess.js`, and `Line`, `Eval`, `moverDrop`, `INACCURACY_DROP`, `PIECE_VALUES`, `criticality` from `@premove/chess-core`. The item kind type comes from `@premove/api-client` (`TodayItem["kind"]`). Both are existing web dependencies.

1. `position.ts`: `toFen(epd)` appends ` 0 1`. Items store an EPD (`TodayItem.epd`), and chess.js needs a full FEN. Also `sideToMove(fen)` and `moverView(eval, fen)` (the eval from the mover's view, cp or mate). One small file, so the other files share one helper.
2. `null-move.ts`:
   - `nullMoveFen(fen): string | undefined`. Swaps the side to move and clears the en passant square. Returns undefined when the side to move is in check (Cowork note 1). chess.js would reject that FEN, and the "threat" makes no sense there.
   - Review change 2: mates are handled before cp, never subtracted as numbers. The mover's own mate means no threat. A null-move mate for the opponent is a threat even when the real eval is a lost mate.
   - `findThreat(fen, positionLine, nullLines): Threat | undefined`. `Threat = { uci, san, mate }`. A threat exists when the null-move best line is a mate for the opponent, or it gains the opponent `THREAT_CP = 200` (2 pawns) or more over the real position's best eval. Both evals come in White view, so the gain is a signed difference.
3. `judge.ts`:
   - `isOwnGameCorrect(fen, moveUci, solutionUci, best, after?)`. Right when the move equals the solution. Else right when `moverDrop(fen, best.eval, after.eval) < INACCURACY_DROP`. Without `after`, a non-solution move returns `"needs-engine"`, so part 3 knows to search.
   - `isPuzzleMoveCorrect(fen, moveUci, expectedUci, isLast)`. Right when it equals the stored move. On the last move, any checkmate counts, as on Lichess.
   - Promotion moves compare with the promotion letter (`e7e8q` is not `e7e8n`).
4. `line.ts`:
   - `startPuzzle(epd, solution)` gives `{ fen, index }`. `playPuzzleMove(state, uci)` returns `wrong`, or `correct` with the opponent's reply played and the next state, or `solved`.
   - `toSan(fen, ucis): string[]` and `numberedLine(fen, ucis)` ("1. Nf3 d5 2. ..." with "1... d5" when Black starts). Hint 3 and the refutation stepper use them.
   - `refutationSteps(fen, pv): { fen, san }[]`. One step per ply, for the "why not my move" stepper in part 3.
5. `hints.ts`:
   - `isForcing(fen, uci)`: capture, check or promotion. Same rule as `is_forcing` in `api/src/premove/sessions/candidates.py`.
   - `hint1(fen, bestUci, threat)`: "What does your opponent threaten?" when `threat` is set. Else "Which checks and captures do you have?" when the best move is forcing. Else "Which of your pieces does the least?". In check, the caller passes no threat, since `nullMoveFen` gave no position to search.
   - `hint2(fen, bestUci)`: "What can your knight on f3 do?". The piece name comes from the from-square.
   - `hint3(fen, pv)`: "The engine plays 1. Nf3 d5 2. c4." Built with `numberedLine`.
6. `why.ts`:
   - `Fact = "mate" | "material" | "stops-threat" | "promotes"`, checked in that order.
   - `lineFacts(fen, line, threatBefore, threatAfter): Set<Fact>`. Mate: the line's eval is a mate for the mover. Material: the mover's material (king left out) after the first 6 plies of the pv is 2 or more points above the start. Promotes: one of the mover's moves in those 6 plies promotes. Stops a threat: `threatBefore` is set and `threatAfter` is not. `threatAfter` is the null-move threat on the position after the best move and the opponent's reply (pv plies 1 and 2). Part 3 runs that search.
   - `positionFacts(fen, lines, threatBefore)`: the union of `lineFacts` over all MultiPV lines, plus "material" when the opponent has a hanging piece (`hangingPieces`), plus "promotes" when any legal move promotes, plus "stops-threat" when `threatBefore` is set. This is the Cowork note 2 check: a fact true for any line or the board is never a distractor.
   - `whyCheck({ fen, lines, threatBefore, threatAfter, seed })`: returns undefined unless `criticality(fen, lines)` is `critical`. (`splitObvious` cannot help here: the item holds no previous move. A critical position stays critical or becomes obvious, and both pass, so `critical` is the full test.) The answer is the first true fact of the best line. Distractors are facts not in `positionFacts`. Fewer than 2 distractors, or no true fact, means no check. Choice order comes from a small string hash of `seed` (the item id), so tests are stable and the answer does not sit in one slot.
7. `choices.ts`:
   - `blunderChoices(fen, playedUci, lines, seed, role)`: `lines` is the browser MultiPV 3 search (100,000 nodes, deeper than the 10,000 node shallow pass the analysis kept). Returns `{ drop: true }` when the played move is `lines[0]` or `lines[1]` (Cowork note 3). Else the played move plus the top 2, duplicates dropped, as SAN choices in seeded order. Fewer than 2 choices also drops the item.
   - Review change 1: with role `close` it never drops. It builds choices from the played move plus the top lines that differ from it.
8. `focus.ts`:
   - `nextGameFocus(results)`: `results` holds `{ kind, role, correct, skipped, dropped }` per item. A miss is not correct and not dropped. The kind with the most misses picks one sentence from a fixed table of 5 kinds. Ties and zero misses use the warm-up item's kind.
   - Table, one plain sentence each. Example for `puzzle`: "Before each move, list every check and capture for both sides." Cowork may edit the wording.

## Steps (in order, with file paths)
1. `git switch main && git pull --ff-only`, then `git switch -c feat/session-player-logic`.
2. Tests first. Write all 8 `web/lib/session/*.test.ts` files. Run `npm run test -w @premove/web -- lib/session` and confirm they fail on missing modules.
3. Write `position.ts`, `null-move.ts`, `line.ts`, `judge.ts` in that order. Run the tests after each.
4. Write `hints.ts`, `why.ts`, `choices.ts`, `focus.ts`. Run the tests after each.
5. Append one line to `docs/process/issues-log.md` (text under Docs).
6. Docs: `ARCHITECTURE.md` web row, `phase-d-decisions.md` "Session player" block (see Docs).
7. Run the checks under "Done means".
8. Commit on `feat/session-player-logic`. Push, open the PR, confirm CI is green, run /handoff. /handoff comes before merge review.

## Files to create or change
- New: `web/lib/session/{position,null-move,judge,line,hints,why,choices,focus}.ts` and a `.test.ts` beside each (16 files).
- Change: `docs/process/issues-log.md`, `docs/product/phase-d-decisions.md`, `ARCHITECTURE.md`.
- `position.ts` is the one file the split plan did not list. It holds the EPD to FEN helper that 6 files share.

## Tests (written first for chess logic)
Vitest. Every FEN holds both kings (lesson: chess.js rejects FENs without them). Engine results are hand-written `Line` objects.
- position: an EPD becomes a FEN that chess.js loads. Mover view flips the sign for Black. A mate eval keeps its kind.
- null-move: side swapped, en passant square cleared, castling kept. In check gives undefined (Cowork note 1). A null line with mate for the opponent is a threat. A gain of 199 cp is no threat, 200 cp is one. Black to move works. The mover's own mate gives no threat. A null-move mate against a lost mate is a threat (review change 2).
- judge: the solution is right. A non-solution move inside 5 points is right, at 5 points or more wrong. A non-solution move without `after` gives `needs-engine`. Puzzle: the stored move is right, another move wrong. A different mate on the last move is right. A different mate on a middle move is wrong. Promotion letter matters.
- line: a 3-move puzzle steps user, reply, user and ends `solved`. A wrong move leaves the state unchanged. `numberedLine` with Black to move starts "1...". `refutationSteps` gives one step per ply with matching SAN.
- hints: in check gives the forcing or quiet template, never the threat one. Threat set gives the threat question. Forcing best move (capture, check, promotion, one case each). Quiet best move. `hint2` names knight, bishop, rook, queen, king and pawn. `hint3` text.
- why: non-critical gives undefined. Mate line gives "mate" as the answer. Material gain over 6 plies (a hanging queen line). "Wins material" is not a distractor when the second line also wins material (Cowork note 2 example). "Stops a threat" is not a distractor when a threat exists before. "Promotes" is not a distractor when a legal promotion exists. Fewer than 2 distractors gives undefined. Same seed, same order.
- choices: a close item whose played move equals `lines[1]` still gives choices (review change 1). Played move equal to the top line drops the item. Played equal to the second line drops it (Cowork note 3). Played as the third line keeps it: 3 choices. Duplicate removal. One legal move position drops. Same seed, same order. SAN text checked.
- focus: most misses wins. Tie uses the warm-up kind. No misses uses the warm-up kind. Dropped and correct items are not misses. Skipped items are misses.

## Done means (each check has a command and its expected result)
- `npm run test -w @premove/web -- lib/session`: all new tests pass.
- `npm run test -w @premove/web`: all web tests pass, 0 failed.
- `npm run typecheck -w @premove/web`: passes.
- `npm run lint -w @premove/web` and `npm run format:check -w @premove/web`: clean.
- No Docker, no API tests: nothing in `api/` changes.
- `git diff --stat main`: about 600 lines or fewer, about half tests.

## Docs (what this change updates: docstrings, reference, how-to, ADR, README, glossary)
- TSDoc on every exported function and constant (`THREAT_CP`, the focus table).
- `docs/product/phase-d-decisions.md` "Session player" block: the three Cowork rules as decided (threat hint skipped in check, distractors false for the whole position, which-blunder drop), `THREAT_CP = 200`, and the 6-ply window for material and promotion.
- `ARCHITECTURE.md` web row: add `lib/session` (pure player rules, no engine calls).
- `docs/process/issues-log.md`, one line:
  `2026-11-24 | D5 part 2 | `_rated_attempts` reads every rated attempt of the user to find first attempts. Its cost grows with account age | open | Fix: a `first_try` flag set at insert`
- No ADR: no new technology.

## Decisions for Shrish (plain language: options, recommendation, why)
1. A dropped which-blunder item still needs an attempt row, because `complete` checks one attempt per item. Options: (a) save it as skipped with 0 hints and 0 ms (recommended), (b) add an API path that removes the item from the session. (a) needs no API change, and skips stay out of the rating. Part 2 only returns `{ drop: true }`. Part 4 sends the row. `focus` treats dropped items as not missed.
2. Threat size: 2 pawns (200 cp) gain over the real eval, or mate (recommended, from the player rules). A lower bar fires the threat hint on small positional threats the user cannot name.
3. "Stops a threat" needs one more engine search per critical item (null move after the best move and the reply). Options: (a) run it (recommended), since it only runs on critical positions after a correct first move, (b) drop "stops a threat" from the fact list. (b) leaves 3 facts and often too few distractors.

## Risks and things out of scope
- Out of scope: engine calls, the board, the reducer, the clock, the refutation UI (part 3), the page and API calls (part 4), LLM text, saving "why" answers.
- Engine noise: two equal runs disagree on 1 label in 5 (lesson). A which-blunder drop can flip between runs. Part 3 should search once per item and keep the result, including for the close item.
- Material over 6 plies ignores exchanges that finish later. A true gain past ply 6 shows as no fact, which only means no check.
- `THREAT_CP` and the 6-ply window are guesses. Attempts and "why" answers (later) will show if they misfire.
- Line count: 16 files. If tests push past 600 lines, split `why.ts` and `choices.ts` into a part 2b PR.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- None. chess.js, `@premove/chess-core` and `@premove/api-client` are already web dependencies. `web/lib/session/` is a new folder inside `web/lib`, not a top-level folder.

## Review (Cowork, 2026-11-24)

Verdict: approved with changes. The file split, the engine-free functions with `Line[]` inputs, and the three part 2 notes are right. One rule breaks "end on a win" and needs a fix.

### Required changes
1. The close item never drops. A close item was solved before, so its blunder was valid when it first showed. Engine noise (1 label in 5) can still flip it now. A drop there ends the session on the item before, which may be a miss. `blunderChoices` takes the item role. With role `close` it never returns `{ drop: true }`: it builds choices from the played move plus the top lines that differ from it. Test: a close item whose played move equals `lines[1]` still gives choices.
2. `findThreat` with mates on both sides. Add tests: the mover has mate in the real position (no threat hint, the mover's own mate matters more), and the null-move line mates while the real eval is already a lost mate for the mover (still a threat). Mate and cp must not be subtracted as numbers. Compare mover-view win chance, or handle mate before cp.
3. Remove the "Risks" bullet that asks part 4 to handle a dropped close item. Change 1 makes it unneeded.

### Decisions
1. Accepted: a dropped item is saved as skipped with 0 hints. Own-game items carry no rating, so the estimate is safe. Add one line to phase-d-decisions: a skipped own-game attempt with `time_ms = 0` means a dropped item.
2. Accepted: 200 cp or mate.
3. Accepted: run the extra null-move search, on critical items only.

### Notes
- Size: if the diff passes about 800 lines, split at `why.ts` and `choices.ts` as the plan says.
- Focus sentences: Cowork reviews the wording in the diff. Keep each one an action for the next real game, under 15 words.
