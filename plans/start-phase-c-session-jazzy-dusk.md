# Plan: Session C5b, board tags

- Status: in progress (reviewed, approve with changes, review changes applied)
- Session: C5b
- Task: Board tags in `packages/chess-core`: center type, hanging piece, missed capture, obvious vs critical. Write `docs/how-to/add-a-tag.md`.
- Branch: `feat/board-tags` (new, from main at 2ba9be3, which holds C5)
- Date: 2026-10-22

## Context
- C5 tagged moves from engine lines and clocks. Its `criticality()` calls a position critical when the second-best move loses 10 points or more.
- Some critical moves are easy to find, for example a recapture. Flagging a fast recapture as `rushed-critical` would mislead the report. C5b splits those off as `obvious`.
- Phase C decisions also promise one position type (open or closed center) and two motifs (hanging piece, missed capture). C6 report cards need all four.
- Row C5b in `docs/product/phase-c-decisions.md`: "Each tag has fixture tests. Values match hand-checked positions."

## Goal
- Pure functions in a new `src/board-tags.ts`. Each one reads a FEN (and moves in UCI) and uses chess.js 1.4.0, which the package already depends on.
- Hand-checked fixtures in a new `fixtures/board-tags.json`. Tests come first.
- A how-to that tells the next session how to add a tag the same way.

## Tag definitions (v1, rule-based)
- `center(fen)`: `"closed"` when a white pawn and a black pawn block each other on the d or e file (the black pawn stands one square in front of the white pawn). `"open"` when no block and at most `OPEN_CENTER_MAX_PAWNS = 2` pawns stand on the d and e files. `"mixed"` otherwise.
- `hangingPieces(fen, color)`: squares of that color's knights, bishops, rooks and queens that the other side attacks, and that are undefended or attacked by a cheaper piece. Values in `PIECE_VALUES` (P 1, N 3, B 3, R 5, Q 9). Pawns and kings never count. Sorted square list.
- `hangsPiece(fenAfter)`: true when the side that just moved has a hanging piece in the position after its move. The side that just moved is the one not to move in `fenAfter`.
- `missedCapture(fenBefore, playedUci, bestUci)`: true when the engine's best move captures a hanging opponent piece and the played move does not land on that square.
- `splitObvious(position, fenBefore, bestUci, previous?)`: returns `"obvious"` when `position` is `"critical"` and the best move is easy to see. Any other value passes through unchanged. Easy to see means one of:
  1. Check evasion: the mover is in check and has at most `CHECK_EVASION_MAX_MOVES = 2` legal moves (review change 1).
  2. Recapture: the opponent's last move was a capture (`previous.san` has `x`) and the best move lands on the same square. `previous` is `{ uci, san }` of the opponent's last move. Without it, this rule is skipped.
  3. Only capture: the best move is the only legal capture in the position (see Decision 2).
- `Criticality` in `src/move-tags.ts` gains `"obvious"`. `criticality()` stays gap-only and unchanged. `timeUse()` needs no change: it flags only `"critical"`, so obvious moves are never `rushed-critical`.
- Motif tags are board facts. C6 counts them only on moves with an error class of inaccuracy or worse. The engine stays the source of truth.

## Steps (in order, with file paths)
1. `git checkout main`, `git pull`, `git checkout -b feat/board-tags`.
2. Write `packages/chess-core/fixtures/board-tags.json` with the cases under "Tests". Each case has `name`, `note` (the hand check) and `expected`.
3. Extend `packages/chess-core/src/test-fixtures.ts`: a `BoardCases` type and a `boardCases` export that reads `board-tags.json`, the same way `tagCases` reads `move-tags.json`.
4. Add one case to `fixtures/move-tags.json` under `timeUse`: an obvious position with a fast move gives no tag.
5. Write `packages/chess-core/src/board-tags.test.ts` with `it.each` per section, like `move-tags.test.ts`. Run `npm test -w @premove/chess-core`. The new tests fail (module missing).
6. Write `packages/chess-core/src/board-tags.ts`: `PIECE_VALUES`, `OPEN_CENTER_MAX_PAWNS`, type `Center`, `center`, `hangingPieces`, `hangsPiece`, `missedCapture`, `splitObvious`. Use chess.js `get`, `attackers`, `inCheck`, `moves({ verbose: true })`. TSDoc on every export, like `move-tags.ts`.
7. Add `"obvious"` to `Criticality` in `src/move-tags.ts` and update its TSDoc.
8. Export the new names and types from `src/index.ts`.
9. Run tests, typecheck, lint and format for chess-core, plus `npm run typecheck --workspaces` (the web lab reads `Criticality`).
10. Write `docs/how-to/add-a-tag.md`. Update the docs under "Docs". Record the Cowork answers to the C5 issues in `docs/process/issues-log.md` (review change 2).
11. Commit on `feat/board-tags`. Push, open the PR, confirm CI is green, run /handoff. /handoff comes before merge review.

## Files to create or change
- Create: `packages/chess-core/src/board-tags.ts`, `src/board-tags.test.ts`, `fixtures/board-tags.json`, `docs/how-to/add-a-tag.md`.
- Change: `packages/chess-core/src/move-tags.ts` (one union member, TSDoc), `src/index.ts`, `src/test-fixtures.ts`, `fixtures/move-tags.json` (one case), `fixtures/README.md`, `README.md`.
- Change docs: `docs/reference/glossary.md`, `docs/product/phase-c-decisions.md`, `docs/README.md`, `docs/product/coaching-and-curriculum.md` (line 36 only if wording differs).
- Estimate: about 350 changed lines, under the 400 limit.

## Tests (written first for chess logic)
All FENs were checked with chess.js 1.4.0 during planning (legal positions, check state, legal captures, d and e pawn counts). Synthetic FENs keep both kings, because chess.js rejects a FEN without them.

`center`
- Start position: 4 pawns on d and e files, no block. `mixed`.
- French Advance `rnbqkbnr/ppp2ppp/4p3/3pP3/3P4/8/PPP2PPP/RNBQKBNR b KQkq - 0 3`: e5 blocked by e6. `closed`.
- QGD Exchange (Carlsbad) `rnbqkb1r/ppp2ppp/5n2/3p4/3P4/2N5/PP2PPPP/R1BQKBNR w KQkq - 0 5`: d4 blocked by d5. `closed`.
- Scotch `r1bqkbnr/pppp1ppp/2n5/8/3NP3/8/PPP2PPP/RNBQKB1R b KQkq - 0 4`: e4 and d7, 2 pawns, no block. `open` (edge at 2).
- Open Sicilian `rnbqkbnr/pp2pppp/3p4/8/3NP3/8/PPP2PPP/RNBQKB1R b KQkq - 0 4`: e4, d6, e7, 3 pawns, no block. `mixed` (edge at 3).
- Pawns that passed each other `8/8/8/3P4/3p4/8/8/K6k w - - 0 1`: white d5, black d4 is no block. `open`.

`hangingPieces`
- `4k3/8/8/3p4/4N3/8/8/4K3 w - - 0 1`: Ne4 attacked by d5 pawn, undefended. White `["e4"]`. Black `[]` (d5 pawn is attacked but pawns never count).
- `4k3/8/5n2/8/4N3/3P4/8/4K3 w - - 0 1`: Ne4 attacked by Nf6, defended by d3. White `[]`. Nf6 attacked by Ne4, undefended. Black `["f6"]`.
- `7k/8/8/8/8/5n2/3R4/3R3K w - - 0 1`: Rd2 attacked by Nf3, defended by Rd1. Cheaper attacker, so white `["d2"]`.
- A king in check is not listed: `4k3/8/8/8/8/8/8/r3K3 w - - 0 1`, white `[]`.
- Known v1 limit, pins ignored: `4k3/8/5n2/1b6/4N3/3P4/4K3/8 w - - 0 1`. Ne4 attacked by Nf6. Its only defender, d3, is pinned by Bb5 (no legal d3 moves). v1 still counts d3, so white `[]`. The note says a correct answer would be `["e4"]`.

`hangsPiece`
- `4k3/8/8/3p4/4N3/8/8/4K3 b - - 0 1`: White just moved and Ne4 hangs. `true`.
- Same board, `w` to move: Black just moved and has no hanging piece. `false`.

`missedCapture`
- `4k3/8/5n2/8/4N3/3P4/8/4K3 w - - 0 1`, best `e4f6`, played `e1d2`: `true`.
- Same, played `e4f6`: `false`.
- Same, best `e1d2` (quiet best move): `false`.
- `4k3/8/8/3p4/4P3/8/8/4K3 w - - 0 1`, best `e4d5`, played `e1d2`: pawn capture, pawns never hang. `false`.

`splitObvious` (position `"critical"` unless named)
- Recapture: `r1bqkbnr/1ppp1ppp/p1B5/4p3/4P3/5N2/PPPP1PPP/RNBQK2R b KQkq - 0 4`, best `d7c6`, previous `{ uci: "b5c6", san: "Bxc6" }`. Two legal captures, so only the recapture rule applies. `obvious`.
- Same FEN, no `previous`: `critical`.
- Check with 3 evasions: `4k3/8/8/8/8/8/8/r3K3 w - - 0 1`, best `e1e2`. In check, 3 legal moves, no captures. `critical` (review change 1).
- Check evasion: `4k3/8/8/8/8/8/8/r6K w - - 0 1`, best `h1h2`. In check, 2 legal moves (Kg2, Kh2), no captures. `obvious`.
- Only capture: `4k3/8/8/3p4/4P3/8/8/4K3 w - - 0 1`, best `e4d5`. One legal capture. `obvious`.
- Same FEN, best `e1d2` (quiet): `critical`.
- C5 fixture `r1bqkbnr/pppp1ppp/8/8/3nP3/8/PPP2PPP/RNBQKB1R w KQkq - 0 5`, best `d1d4`, previous `{ uci: "c6d4", san: "Nxd4" }`: `obvious`.
- `flexible` passes through as `flexible`. `undefined` passes through as `undefined`.

`timeUse` (in `move-tags.json`)
- Criticality `obvious`, move under half the budget, 30 s or more left: no tag.

## Done means (each check has a command and its expected result)
- `npm test -w @premove/chess-core`: all pass, about 104 + 30 tests.
- `npm run typecheck --workspaces`: exit 0.
- `npm run lint -w @premove/chess-core` and `npm run format:check -w @premove/chess-core`: exit 0.
- `npm test -w web`: 35 passed (no web change expected).
- `uvx pre-commit run --all-files`: passed, gitleaks clean.
- PR open from `feat/board-tags`, CI green.

## Docs (what this change updates)
- `docs/how-to/add-a-tag.md` (new). Steps: name the tag in the glossary first, write fixture cases with a hand-check note, add the loader type in `test-fixtures.ts`, write the failing test, write the function with TSDoc and named constants, export it from `index.ts`, update the chess-core README. Rules: pure function, FEN and UCI in, no engine calls, thresholds as named constants, fixtures shared with the Phase D Python port, use chess.js only (no lila or chessops code). Same style as `add-a-migration.md`.
- `docs/reference/glossary.md`: new rows for center type (open, closed, mixed), hanging piece, missed capture. Obvious move row loses "Planned for C5b" and gets the three rules and the `"obvious"` code value.
- `packages/chess-core/README.md`: board tag entry points, update the "Session C5b" sentence.
- `packages/chess-core/fixtures/README.md`: describe `board-tags.json`.
- `docs/product/phase-c-decisions.md`: a C5b result line under "Move classification and tags".
- `docs/README.md`: list the new how-to.

## Decisions for Shrish
1. Center values. A: `open`, `closed`, `mixed`. B: `open` and `closed` only (closed when a block exists, else open). Recommend A. Forcing every position into two groups puts the start position and Sicilians in "open", which muddies "you score better in open centers". Cards can ignore `mixed`.
2. "The only legal move class" rule. A: the best move is the only legal capture. B: every legal move belongs to one piece (for example only king moves). Recommend A. Captures are what players check first, and one available capture is easy to spot. B is rare outside check, and check is already its own rule.
3. Hanging piece definition. A: attacked and (undefended or attacked by a cheaper piece), pieces only, pins ignored. B: attacked and undefended only. Recommend A. A rook attacked by a knight is lost even when defended. Pawns stay out so "hanging pawns" in the curriculum keeps its structure meaning.
4. Where "obvious" lives. A: `criticality()` stays gap-only. `splitObvious()` refines it. B: `criticality()` returns `"obvious"` directly. Recommend A. The `/lab` check and the ADR 0012 numbers keep the same meaning. C5 fixtures on empty boards keep working, because chess.js rejects FENs without kings.

## Risks and things out of scope
- A check evasion counts as obvious only with at most 2 legal moves (review change 1). With more evasions, the position stays critical. C6 can tune the constant if cards look wrong.
- Pins and x-rays are ignored in `hangingPieces`. A pinned defender still counts. One fixture records this limit.
- `hangsPiece` flags any hanging piece after the move, also one left hanging from before. Even trades also flag (a knight that captured and stands attacked by a pawn). C6 counts motifs only on error moves, which filters both.
- python-chess `attackers()` also ignores pins, so the Phase D port can match these fixtures.
- Out of scope: wiring tags into `/lab` or a report (C6), the criticality fix (C6), more motifs (Phase E).

## New dependencies, services or top-level folders
- None. chess.js 1.4.0 is already a chess-core dependency and has `attackers`, `inCheck` and verbose `moves`.

## Review (Cowork, 2026-10-22)
Verdict: approve with changes.

Checked: every rule reads only the board, uses chess.js, and has named constants. The FENs were checked for legality during planning, and each case carries its hand check. `criticality()` stays gap-only, so the ADR 0012 numbers keep their meaning. `timeUse()` needs no change, because it flags only `critical`. The pin limit is recorded as a fixture, and python-chess has the same limit, so the Phase D port can match.

Required changes:
1. Narrow the check-evasion rule. In check with several evasions and only one that holds is a classic critical position, and players often blunder there. Count a check evasion as obvious only when the mover has at most `CHECK_EVASION_MAX_MOVES = 2` legal moves. Change the existing fixture (3 legal moves) to expect `critical`, and add a case with 2 legal moves that expects `obvious`. Update the glossary row and the risk line.
2. Record my answers to the open C5 issues in `docs/process/issues-log.md`:
   - Hash noise: answered. C6 first measures a noise floor with two one-pass runs on the same moves, before it picks a criticality fix.
   - Criticality bar: keep open, note for C6. Cards show rates (for example "you rush 20 % of critical moves"), not single labels. C6 judges the shallow-line error on the rate a card shows. In C5, shallow lines found 132 critical moves against 139 in the full run.
   - `test-fixtures.ts`: answered, fine as a test-only helper.
   - Web Vitest under load: answered. Run unit tests after bench runs, not during.

Decisions: accept all 4 as recommended (1 A, 2 A, 3 A, 4 A).

Notes:
- `missedCapture` reads hanging pieces in the position before the move. A played move that captures a different hanging piece still counts as missed. Fine for v1, since C6 counts motifs only on error moves.
