# D5 part 3: board, item player reducer, clock, engine adapter, refutation stepper

- Status: done. 3a merged (#88), 3b merged (#89). 3c done on `feat/session-player-item` (PR #90). The phone check ran over Wi-Fi, not USB: decision 5 changed (see phase-d-decisions)
- Session: D5 part 3 of 4 (split into 3a, 3b, 3c, sequential PRs)
- Task: part 3 row of plans/refactored-frolicking-alpaca-of-1cc26f8c-2e47-4ca3-8ded-989dc46a263a.md, under its "Player rules" and the "Session player (D5)" block of docs/product/phase-d-decisions.md
- Branch: 3a `feat/session-player-board`, 3b `feat/session-player-reducer`, 3c `feat/session-player-item`. Each branches from main after the previous PR merges. No stacking.
- Date: 2026-11-25

## Context (pickup summary)
- Stopped at: D5 part 2 is merged (#85, #87 on main, `2a79799`). #86 closed when its base branch was deleted, so #87 replaced it.
- Part 2 gave pure rules in `web/lib/session/`: `position`, `null-move`, `judge`, `line`, `hints`, `why`, `choices`, `focus`. Nothing calls them yet.
- Open issue (issues-log line 263): `blunderChoices` returns 1 choice for a close item with no other line. Part 3 decides how to show it.
- Engine today: `startEngine(ENGINE_URL)` in `web/lib/engine/worker-engine.ts` gives an `Engine` with `analyze(fen, limit, multiPv)`. Its listener is single: two searches at once break it.
- Next step: part 3 in three PRs, then part 4 (`/session` page, API calls, end screen).

## Goal
- One item plays end to end in the browser on a plain board, from a `TodayItem` and an engine, and returns an attempt body (`item_id`, `correct`, `hints_used`, `time_ms`, `skipped`).
- Engine work per item is searched once and kept, so a repeat search cannot change the item mid-play.
- Engine time per item is measured on a real phone, and the numbers are in the docs.
- Unstyled: layout classes only (`grid grid-cols-8`, square size). C6b styles it.

## PR split (sequential, each from main after the previous merge)

| PR | Branch | Content | Est. lines |
|---|---|---|---|
| 3a | feat/session-player-board | CLAUDE.md lesson. Board with promotion picker, item clock and hook, refutation stepper. Tests | 430 |
| 3b | feat/session-player-reducer | Item player reducer and hint text selector, tests first | 490 |
| 3c | feat/session-player-item | Engine adapter (once per item, queued), `ItemPlayer` component, dev page `/lab/session`, phone measurement, docs | 590 |

Why this order: the board, clock and stepper need nothing else, so 3a reviews fast. The reducer is the risky logic and gets its own review. 3c wires both to the engine.

## Player rules this part adds (Cowork please check)
1. Item search, once per item: MultiPV 3 at 100,000 nodes in the item position. The threat search (MultiPV 1 of `nullMoveFen(fen)` for `findThreat`, skipped in check) runs on demand only: when the user asks for hint 1, or when the item reaches `why-pending`. The adapter keeps each in a `Map` keyed by FEN for the whole session. (Review change 2.)
1b. The reducer gets a `threat-searched { threat? }` action. Hint 1 waits for it in a short `threat-pending` phase. A failed threat search sends no threat, so hint 1 falls back to the forcing or quiet template. (Review change 3.)
2. After-move search, once per (position, move): MultiPV 1 at 100,000 nodes in the position after the user's move. Kept in a `Map`, so the same wrong move always gets the same verdict and the same refutation.
3. One search at a time: the adapter chains searches on one promise queue. `startEngine` has one listener, so parallel calls would mix lines.
4. Threat after the best move (why check only): run only when the position is critical and a threat existed before. The position after the first two plies of the best line gets one null-move search. Its real eval is the best line's eval, so no second search. This adds at most one search per item.
5. Move to find: puzzles use the stored line. Own-game items (`better_move`, `anything_here`, `conversion`) use `solution_uci[0]`. Hint 2 and hint 3 point at that move. Hint 3 shows the browser line that starts with it, or the move alone when no line starts with it. So a hinted move is always judged correct at once.
6. Which blunder: `blunderChoices(fen, solution_uci[0], lines, item_id, role)`. A wrong pick is marked, and the user picks again until right. `correct` means the first pick was right. No hint ladder and no why check here.
7. Close which-blunder with fewer than 2 choices: it plays as "find the better move" in the same position. The target is the browser's best move, judged like an own-game item. The session still ends on a correct move. (Decision 2.)
8. Dropped item: `blunderChoices` drop ends the item at once with `skipped = true`, `hints_used = 0`, `time_ms = 0`, as the part 2 rule says.
9. Wrong move: own-game moves that are not the target wait for the after-move search. Within `INACCURACY_DROP` counts as correct. Else the stepper shows the refutation, then the user retries. Puzzles: a wrong move gets the same search for its refutation.
10. After a user move, no legal reply: checkmate counts as correct. Stalemate uses a 0 cp eval.
11. Close item: a wrong move raises `hints_used` by one, up to 3. So three wrong moves show the line, and the last action is still a correct move. Skip is hidden and the reducer ignores it.
12. Why check: shown when the item ends with `correct = true`, never mid-puzzle. The answer is not saved. (Decision 4.)
13. Clock: starts when the board first accepts moves, pauses while `document.visibilityState` is hidden, stops when the item is solved or skipped. The why check is not timed. (Decision 3.)
14. `correct = wrongTries === 0 && hintsUsed === 0 && !skipped`, as the API rule requires.

## Steps (in order, with file paths)

### 3a, feat/session-player-board
1. `git switch main && git pull --ff-only`, then `git switch -c feat/session-player-board`.
2. First commit: the plan, the Cowork CLAUDE.md lines, `tools/merge-pr.ps1` and `docs/how-to/merge-a-pr.md`, unchanged (review change 1). The lesson is already in.
3. `web/app/session/board.test.tsx` (failing), then `web/app/session/board.tsx` (`"use client"`):
   - Props: `fen`, `orientation: "white" | "black"`, `disabled?`, `lastMove?`, `onMove?(uci)`.
   - 64 `<button>`s from `new Chess(fen).board()`. Black orientation reverses ranks and files. Each `aria-label` is square plus piece, for example "e4 white knight". Text is the piece letter (K Q R B N P, lower case for Black).
   - Tap a piece of the side to move: select it, `aria-pressed`. Tap a legal target: `onMove(from + to)`. Tap another own piece: reselect. Tap anything else: clear.
   - A pawn move to the last rank opens the promotion picker: four buttons (queen, rook, bishop, knight) and Cancel. A choice sends `from + to + letter`.
   - Read-only when `disabled` or no `onMove`.
4. `web/lib/session/clock.test.ts` (failing), then `web/lib/session/clock.ts`:
   - Pure: `type Clock = { elapsedMs: number; since: number | null }`, `startClock(now)`, `pauseClock(c, now)`, `resumeClock(c, now)`, `readClock(c, now)`, `formatClock(ms)` giving `m:ss`.
   - Hook `useItemClock(running: boolean)`: keeps a `Clock` in a ref, listens to `visibilitychange`, ticks a display value once per second, returns `{ display, read }`. `read()` gives whole ms.
5. `web/app/session/refutation.test.tsx` (failing), then `web/app/session/refutation.tsx`:
   - Props: `fen` (after the user's move), `pv`, `orientation`, `onRetry`.
   - `refutationSteps(fen, pv)` from `line.ts`. Heading "Why not my move". A read-only `Board` shows the position after the shown plies. "Next move" shows one more ply and its SAN. "Try again" calls `onRetry` at any time.
6. Docs (see Docs, 3a lines). Commit.
7. Run the 3a checks under "Done means".
8. Push `feat/session-player-board`, open the PR, confirm CI is green, run /handoff. /handoff comes before merge review.

### 3b, feat/session-player-reducer (after 3a merges)
1. `git switch main && git pull --ff-only`, then `git switch -c feat/session-player-reducer`.
2. `web/lib/session/player.test.ts` first, all failing. Cases under Tests.
3. `web/lib/session/player.ts`:
   - `ItemSearch = { lines: Line[]; threat?: Threat }`. 3c's adapter returns it.
   - `initPlayer(item: TodayItem): PlayerState` with phase `loading`.
   - Phases: `loading`, `move`, `threat-pending`, `checking { uci }`, `refutation { fen, pv }`, `choose { choices, wrong }`, `why-pending`, `why { check }`, `done`.
   - Actions: `searched { search }`, `threat-searched { threat? }`, `move { uci }`, `after-searched { fen, uci, lines }`, `retry`, `hint`, `skip`, `pick { uci }`, `why-ready { check? }`, `answer { fact }`.
   - State also holds `mode` (`puzzle`, `own`, `pick`), `target`, `targetPv`, `puzzle` (`PuzzleState`), `fen`, `lastReply`, `wrongTries`, `hintsUsed`, `skipped`, `dropped`.
   - The reducer ignores actions that do not fit the phase, and an `after-searched` whose `fen` and `uci` do not match `checking`. A late engine answer then changes nothing.
   - After a solve with `correct = true` in `own` or `puzzle` mode, the phase is `why-pending` when `criticality(fen, lines)` is `critical`, else `done`.
   - Selectors: `hintText(state)` (`hint1` to `hint3` for `hintsUsed`), `attemptResult(state)` (`correct`, `hints_used`, `skipped`, `dropped`).
4. Update issues-log line 263 to fixed, with rule 7.
5. Docs (3b lines). Commit. Run the 3b checks.
6. Push `feat/session-player-reducer`, open the PR, confirm CI is green, run /handoff.

### 3c, feat/session-player-item (after 3b merges)
1. `git switch main && git pull --ff-only`, then `git switch -c feat/session-player-item`.
2. `web/lib/session/engine.test.ts` (failing, fake `Engine` as in `pool.test.ts`), then `web/lib/session/engine.ts`:
   - `ITEM_LIMIT = { nodes: 100_000 }`, `ITEM_LINES = 3`.
   - `itemEngine(engine: Engine): ItemEngine` with `searchItem(fen)`, `searchThreat(fen)`, `searchAfter(fen, uci)`, `threatAfter(fen, best)`, and `timings` (ms per search, for the lab page).
   - Promise memo per key. A failed search leaves the map, so a retry searches again. One promise queue for all calls (rule 3).
   - Stockfish stays in its worker file: the adapter takes any `Engine`. Callers pass `startEngine(ENGINE_URL)`.
   - The caller that starts the engine ends it. Part 4's session page calls `terminate` on unmount. 3c documents this in TSDoc and phase-d (review change 4).
3. `web/app/session/item-player.test.tsx` (failing, fake `ItemEngine`), then `web/app/session/item-player.tsx` (`"use client"`):
   - Props: `item: TodayItem`, `engine: ItemEngine`, `onDone(body: AttemptBody)`.
   - `useReducer(playerReducer, item, initPlayer)`. Effects: on mount `searchItem`, in `threat-pending` and `why-pending` `searchThreat`, in `checking` `searchAfter`, in `why-pending` `threatAfter` then `whyCheck`. Each effect drops its answer after unmount.
   - Shows: clock, `Board` (oriented to the mover), the opponent's last reply, hint button and hint text, skip (not for close), `Refutation` in `refutation`, choice buttons in `choose`, three fact buttons in `why`.
   - On `done`: `onDone({ item_id, correct, hints_used, skipped, time_ms })`. `time_ms` is 0 for a dropped item, else `read()` from the clock.
4. `web/app/lab/session/page.tsx` and `web/app/lab/session/lab-session-client.tsx`: dev only, 404 in production like `/lab`.
   - Six fixture `TodayItem`s inline (2 `better_move`, 1 `which_blunder`, 1 two-move `puzzle`, 1 `anything_here`, 1 `close`), FENs with both kings.
   - "Play" runs the items one by one in `ItemPlayer` and lists each attempt body.
   - "Measure" runs `searchItem` and one `searchAfter` on every fixture with no play, and shows engine load ms and ms per search and per item, with the median.
5. Laptop check: `npm run dev -w @premove/web`, open `http://127.0.0.1:3000/lab/session`, play all six, run Measure.
6. Phone measurement (real phone, not DevTools throttling). Shrish runs it:
   - Android: USB debugging on, Chrome on the laptop opens `chrome://inspect`, Port forwarding `3000` to `127.0.0.1:3000`.
   - On the phone, open `http://localhost:3000/lab/session`, tap Measure twice (the first run includes WASM load), and send the second table.
   - Pass mark: item search at most 2 s, after-move search at most 1 s, threat search at most 1 s (medians). Over that, part 4 prefetches the next item, and a follow-up lowers nodes. Record the numbers either way.
7. Docs (3c lines, with the phone numbers). Commit.
8. Run the 3c checks. Push `feat/session-player-item`, open the PR, confirm CI is green, run /handoff.

## Files to create or change
- 3a new: `web/app/session/board.tsx`, `board.test.tsx`, `web/app/session/refutation.tsx`, `refutation.test.tsx`, `web/lib/session/clock.ts`, `clock.test.ts`. Change: `CLAUDE.md`, `ARCHITECTURE.md`, `docs/product/phase-d-decisions.md`.
- 3b new: `web/lib/session/player.ts`, `player.test.ts`. Change: `docs/process/issues-log.md`, `docs/product/phase-d-decisions.md`, `ARCHITECTURE.md`.
- 3c new: `web/lib/session/engine.ts`, `engine.test.ts`, `web/app/session/item-player.tsx`, `item-player.test.tsx`, `web/app/lab/session/page.tsx`, `web/app/lab/session/lab-session-client.tsx`. Change: `docs/product/phase-d-decisions.md`, `ARCHITECTURE.md`.
- Reused, not changed: `startEngine`, `ENGINE_URL` (`web/lib/engine/worker-engine.ts`), `Engine` (`web/lib/engine/pool.ts`), `playPuzzleMove`, `startPuzzle`, `refutationSteps` (`line.ts`), `isOwnGameCorrect` (`judge.ts`), `nullMoveFen`, `findThreat` (`null-move.ts`), `hint1` to `hint3` (`hints.ts`), `whyCheck` (`why.ts`), `blunderChoices` (`choices.ts`), `toFen`, `sideToMove`, `playUci` (`position.ts`), `criticality` (`@premove/chess-core`).

## Tests (written first for chess logic)
All vitest in jsdom. FENs hold both kings.
- `board.test.tsx`: 64 squares, a8 first for White and h1 first for Black. Tap e2 then e4 sends `e2e4`. Tapping an opponent piece selects nothing. Reselect works. e7 to e8 opens the picker, knight sends `e7e8n`, Cancel sends nothing. Disabled sends nothing.
- `clock.test.ts`: read while running, pause then resume skips the paused span, `formatClock(65_000)` is `1:05`. Hook with fake timers: a hidden span does not count.
- `refutation.test.tsx`: no ply shown at first, each tap shows one SAN, Next disables at the end, Try again calls `onRetry`.
- `player.test.ts` (3b, first):
  - Moves and picks before `searched` change nothing.
  - Own-game: the target move solves with `correct = true`. A non-critical position ends at `done`. A critical one goes to `why-pending`, and `why-ready` without a check ends.
  - Own-game other move: `checking`. Within the band, correct. Outside, `refutation` with the steps, then `retry`, then the target: `correct = false`, `wrongTries = 1`.
  - A stale `after-searched` (other uci) is ignored.
  - After-move with no lines: mate counts as correct, stalemate is judged at 0 cp.
  - Puzzle: the first right move plays the reply and sets `lastReply`. A mate on the last move solves. A wrong move goes to `checking`, then `refutation`.
  - Threat on demand: hint 1 enters `threat-pending`, `threat-searched` with a threat shows the threat template, and a failed search shows the forcing or quiet template.
  - Hints: up to 3, `hintText` follows the ladder, any hint makes `correct = false`. Hint 3 uses the line that starts with the target.
  - Skip: non-close ends skipped with `correct = false`. Close ignores it.
  - Close: a wrong move raises `hintsUsed` by one.
  - Which blunder: choices built, wrong pick marked and kept in `choose`, right pick ends. First pick right is `correct = true`. A drop ends `skipped` and `dropped`. A close item with one choice switches to `own` mode with the browser best move.
  - Why: `answer` ends the item and changes no result field.
- `engine.test.ts` (3c): `searchItem` twice on one FEN runs 1 search. `searchThreat` twice runs 1 search, and none in check. `searchAfter` memo per move. Concurrent calls never overlap in the fake. A failed search searches again on the next call. `threatAfter` plays two plies and runs one null-move search.
- `item-player.test.tsx` (3c): the solution move calls `onDone` with `correct: true, hints_used: 0, skipped: false`. Skip is absent on a close item. A dropped which-blunder sends `time_ms: 0`.

## Done means (each check has a command and its expected result)
Every PR, from `web/` unless noted:
- `npm run test -w @premove/web`: all pass (163 before 3a, plus the new ones), 0 failed.
- `npm run typecheck -w @premove/web`, `npm run lint -w @premove/web`, `npm run format:check -w @premove/web`: clean.
- `git diff --stat main`: near the estimate in the split table.
- 3c: `/lab/session` plays all six fixtures on the laptop, and the Measure table shows on the phone. The phone numbers are in phase-d-decisions and the PR body.
- D5 as a whole stays a part 4 check: Playwright plays a full session with a mocked API.

## Docs (what this change updates: docstrings, reference, how-to, ADR, README, glossary)
- `CLAUDE.md`: the stacked PR lesson (3a, first commit).
- `phase-d-decisions.md`, "Session player (D5)": the board and clock lines (3a), rules 5 to 14 (3b), rules 1 to 4 and the phone numbers (3c).
- `ARCHITECTURE.md`: `web/app/session/` row (3a), `web/lib/session/` row grows with `clock`, `player`, `engine`.
- `docs/process/issues-log.md` line 263 to fixed (3b).
- TSDoc on every export. No ADR: no new technology.

## Decisions for Shrish (plain language: options, recommendation, why)
1. Split: three PRs as in the table (recommended). Each stays near 500 lines, the CLAUDE.md split rule. Option: two PRs (board and reducer, then engine and item player), about 700 lines each.
2. Close which-blunder with one choice: play it as "find the better move" with the browser's best move (recommended). The last action stays a real correct move. Option: show the one choice as a single button. That is a free win and teaches nothing.
3. Clock start: when the board first accepts moves (recommended). Engine wait then never counts against the user. Option: from the first frame, as the docs say now. A slow phone search would then add seconds to `time_ms`.
4. Why check timing: when the item ends correct (recommended). It never interrupts a puzzle line. Option: right after the first move, which splits a puzzle in two.
5. Phone check: Android over USB port forwarding (recommended). The phone loads `localhost`, so Next dev needs no config change. If your phone is an iPhone, say so: then the laptop's LAN address needs an `allowedDevOrigins` entry in `next.config.ts`, dev only.
6. Engine limits: 100,000 nodes for every search, MultiPV 3 in the item position, MultiPV 1 elsewhere (recommended). The pass mark in step 3c.6 decides whether part 4 must prefetch. Option: lower nodes now, before any phone numbers.

## Risks and things out of scope
- Out of scope: `/session` page, API calls, start and complete, end screen, next-game focus display, prefetching the next item, styling, drag and drop. All in part 4 or C6b.
- Shift into part 3: `ItemPlayer` renders plain which-blunder choices and why-check buttons, since the reducer owns those phases. Part 4 then keeps the page, the API calls and the end screen.
- Engine noise: two searches at 100,000 nodes can disagree (lesson: 1 label in 5). The memo keeps one answer per item and per move, but a new session on the same item can differ. Accepted.
- Search time on old phones may pass the mark. Prefetch in part 4 hides the item search. The after-move search shows a short "checking" state.
- `/lab/session` is a dev page with fixtures. It never ships: production returns 404.
- The 5-point band and the 100,000-node limit are guesses. Attempts and phone numbers will tell.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- None. chess.js, the Stockfish worker, `@premove/chess-core` and `@testing-library/react` (already a dev dependency) cover the work. New folders `web/app/session/` and `web/app/lab/session/` sit inside `web/app/`.

## Review (Cowork, 2026-11-25)

Verdict: approved with changes. The sequential split, the reducer with a stale-answer guard, the memo per item and per move, and the one-queue engine adapter are right.

### Required changes
1. 3a first commit. Cowork already wrote these, uncommitted on main: the stacked-PR lesson and three Session handoff lines in `CLAUDE.md`, `tools/merge-pr.ps1` and `docs/how-to/merge-a-pr.md`. Commit them as they are. Skip plan step 3a.2: the lesson is in.
2. Threat search on demand (rule 1). Do not run the null-move search with the item search. Run it, memoized, when the user asks for hint 1 or when the item reaches `why-pending`. Reason: most items never need it, and it sits in the same queue as the after-move search, so it delays the first verdict on a phone. The phone pass mark then reads: item search at most 2 s, after-move search at most 1 s, threat search at most 1 s.
3. The reducer gets a `threat-searched` action. Hint 1 waits for it in a short checking state. A failed threat search falls back to the forcing or quiet template. Add a test for each path.
4. 3c: the item player ends the engine worker it started when the session page unmounts. Part 4 owns the page, so 3c only documents who calls `terminate`.

### Decisions
1. Accepted: three sequential PRs.
2. Accepted: a close which-blunder with one choice plays as "find the better move".
3. Accepted: the clock starts when the board first accepts moves. Update the phase-d line that says "first frame".
4. Accepted: the why check runs when the item ends correct.
5. Decided: Shrish's phone is Android. The phone check uses USB port forwarding as in step 3c.6. No `allowedDevOrigins` entry.
6. Accepted: 100,000 nodes, MultiPV 3 in the item position, MultiPV 1 elsewhere.
