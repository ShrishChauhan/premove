# Plan: C5 move tags (engine and clock tags) and the shallow-lines check

- Status: done
- Session: C5
- Task: move tags in `packages/chess-core`, part 1. Error class, phase, clock buckets, critical vs flexible, time vs criticality. Measure whether shallow MultiPV 2 lines serve critical vs flexible. Add the api-client typecheck script.
- Branch: feat/move-tags
- Date: 2026-10-22

## Handoff summary
- C4c is done. PR #23 adds two-pass to the pool. Main is at aa411a5 with C4c merged.
- Unflagged moves (shallow drop under 1 point, about 62 %) keep their 10,000 node evals and lines (ADR 0012).
- ADR 0012 says C5 must check whether shallow MultiPV 2 lines are good enough for critical vs flexible.
- `packages/api-client` has no typecheck script, so `npm run typecheck --workspaces` fails.
- Next step: plan C5 (this file).

## Context
The C5 row lists eight tags. Tests first, with fixtures, take about 250 source lines and 300 test lines. That is over the 400 line limit. This plan splits the row (Decision 1):
- C5 (this session): the tags that read evals, lines and clocks. Plus the shallow-lines measurement, because the criticality tag depends on it.
- C5b (next session, `feat/board-tags`): open or closed center, hanging piece, missed capture, and `docs/how-to/add-a-tag.md`. These read only the board, with chess.js.

## Goal
- Pure functions in `packages/chess-core` that tag one analyzed user move.
- JSON fixtures with hand-checked expected values, so the Phase D Python port can reuse them.
- A measured answer, in ADR 0012, to "are shallow lines good enough for critical vs flexible".

## Tag definitions (v1)
All win-chance numbers are points from 0 to 100, from `winChance` and `moverDrop` in `src/win-chance.ts`.

| Tag | Input | Rule |
|---|---|---|
| Error class | `fenBefore`, eval before, eval after | `moverDrop` of 15 or more: blunder. 10 or more: mistake. 5 or more: inaccuracy. Else good. These are the Lichess levels (0.3, 0.2, 0.1 on its -1 to 1 scale). The existing test "reaches the Lichess error levels" already pins them |
| Phase | `game.division`, ply | Ply at or after `end`: endgame. At or after `middle ?? DEFAULT_MIDDLEGAME_PLY`: middlegame. Else opening. The fallback matches `analysisJobs` (Decision 4) |
| Time spent | clocks | Previous own clock (or `clock.initialCs` on the first own move), plus increment, minus `clockAfterCs`. Lichess adds the increment into the clock after the move. Floor at 0. Undefined without clocks |
| Clock bucket | clocks | Time left before the move: under 30 s, 30 to 120 s, over 120 s |
| Criticality | `fenBefore`, the 2 lines | Gap = `moverDrop(fenBefore, line1.eval, line2.eval)`, the loss for playing the second-best move. Gap 10 or more: critical (second best is a mistake). Gap under 2: flexible (several moves keep the eval). Else normal. One line only: forced. No lines (Lichess evals): undefined |
| Time vs criticality | criticality, time spent, time left, clock | Move budget = (initial + 40 x increment) / 40, the Lichess game-length estimate split over 40 moves. Rushed critical: critical, spent under half the budget, time left 30 s or more. Slow flexible: flexible, spent over twice the budget. Else undefined. Under 30 s the clock forces fast moves, so the rushed flag skips them |

Each threshold is one exported named constant: `INACCURACY_DROP`, `MISTAKE_DROP`, `BLUNDER_DROP`, `CRITICAL_GAP`, `FLEXIBLE_GAP`, `CLOCK_BUCKET_LIMITS_S`, `FAST_SHARE`, `SLOW_SHARE`.

Example, 3+2 blitz: budget = (180 + 80) / 40 = 6.5 s. Fast is under 3.25 s. Slow is over 13 s.

## Steps (in order, with file paths)
1. Read the Review section. Apply its required changes. Check out main, pull, create `feat/move-tags`.
2. api-client typecheck (own commit):
   - `packages/api-client/package.json`: add `"typecheck": "tsc --noEmit"` and devDependency `"typescript": "^5"`. Same range as chess-core.
   - `.github/workflows/ci.yml` line 139: `npm run typecheck -w @premove/chess-core -w @premove/api-client`.
   - Run `npm install --silent`, then `npm run typecheck --workspaces`. Fix type errors if any appear, or stop and report them.
3. Move the `Line` type to chess-core (own commit):
   - Add `Line = { uci: string; eval: Eval }` to `packages/chess-core/src/types.ts`. Export it from `src/index.ts`.
   - `web/lib/engine/pool.ts`: import `Line` from `@premove/chess-core`. Keep `export type { Line }` so web imports keep working.
4. Tests first. Write `packages/chess-core/fixtures/move-tags.json` and the failing tests:
   - `src/clock.test.ts`: time spent and clock bucket.
   - `src/move-tags.test.ts`: error class, phase, criticality, time vs criticality.
   - Run `npm test -w @premove/chess-core`. The new tests fail (functions missing).
5. Write `packages/chess-core/src/clock.ts`: `timeSpentCs(game, ply)`, `clockBucket(game, ply)`, `moveBudgetCs(game)`.
6. Write `packages/chess-core/src/move-tags.ts`: `errorClass`, `phase`, `criticality`, `timeUse`, the constants, and the union types `ErrorClass`, `Phase`, `ClockBucket`, `Criticality`, `TimeUse`. Export all from `src/index.ts`. TSDoc on each export.
7. Run tests, typecheck, lint and format for chess-core. All pass.
8. Shallow-lines measurement in `/lab` (own commit):
   - `web/app/lab/lab-client.tsx`: after a one-pass run, keep each engine move's lines in a ref, keyed by game id and ply. After a two-pass run on the same jobs, compare `criticality` on moves with `pass: "shallow"`: shallow lines against the one-pass 50,000 node lines. Add `run.criticality` to the JSON: compared moves, agreement share, and a 4 x 4 count table (forced, flexible, normal, critical), plus the count of reference critical moves next to precision and recall. Under 20 reference critical moves, the result is marked low confidence (as in C4b).
   - `web/e2e/lab-run.spec.ts`: `LAB_COMPARE=1` runs one pass, then two-pass, on the same fetch. It writes `test-results/lab-critical.json`.
   - Run on the laptop: `LAB_BENCH=1 LAB_COMPARE=1 LAB_USER=thibault LAB_IGNORE_LICHESS=1 npx playwright test lab-run` in `web/`.
   - A node-limited single-thread search gives the same lines on any device, so the busy laptop is fine. Speed does not matter here.
9. Record the result in ADR 0012, "Follow-up (C5)". Bar (Decision 2): among unflagged moves, critical labels from shallow lines have precision and recall of 90 % or more against the full lines. If the bar fails, record the miss and the options for C6. No tuning this session.
10. Docs (list below). Run `uvx pre-commit run --all-files` and `npm run format:check -w @premove/web`.
11. Push `feat/move-tags`, open the PR, confirm CI is green, run /handoff. /handoff comes before merge review.

## Files to create or change
- Create: `packages/chess-core/src/clock.ts`, `src/clock.test.ts`, `src/move-tags.ts`, `src/move-tags.test.ts`, `fixtures/move-tags.json`
- Change: `packages/chess-core/src/types.ts`, `src/index.ts`, `README.md`, `fixtures/README.md`
- Change: `packages/api-client/package.json`, `package-lock.json`, `.github/workflows/ci.yml`
- Change: `web/lib/engine/pool.ts` (import `Line`), `web/app/lab/lab-client.tsx`, `web/e2e/lab-run.spec.ts`
- Change docs: see Docs.
- Estimate: about 140 source lines, 180 test lines, 50 lab lines, plus fixture JSON and docs.

## Tests (written first for chess logic)
`fixtures/move-tags.json` holds cases as `{ name, input, expected, note }`. `note` shows the hand arithmetic. Vitest loops over the cases.
- Error class: drops just under and at 5, 10 and 15 points. Both colors. Mate kept (drop 0). Mate lost to a won cp eval.
- Phase: before `middle`, at `middle`, at `end`. `middle` missing (ply 19 and 20). `end` missing.
- Time spent and bucket: 3 real moves from `pgn/` games, hand-checked against their `[%clk]` comments. One first own move of each color (uses `initialCs`). One move with increment. A game without clocks gives undefined. Bucket edges at 30 s and 120 s.
- Criticality: hand-entered lines. Gap at 9.9 and 10 (normal, critical). Gap 1.9 and 2 (flexible, normal). Both colors (the gap is from the mover's view). One line (forced). No lines (undefined). Mate in line 1, cp in line 2.
- Criticality on real positions: 3 hand-checked FENs: one only-move position (a recapture), one quiet position with several equal moves, one forced position with one legal move. Each note records the engine, build, node or depth limit and MultiPV, so a rerun gives the same lines (review change 3).
- Time use: rushed critical, fast critical under 30 s (no flag), slow flexible, slow critical (no flag), no clock (undefined). Budget for 3+2 and 1+0.

## Done means (each check has a command and its expected result)
- `npm test -w @premove/chess-core`: all pass, about 47 old plus the new cases.
- `npm run typecheck --workspaces`: exit 0, including api-client.
- `npm run lint -w @premove/chess-core -w @premove/api-client -w @premove/web`: no errors.
- `npm run format:check -w @premove/chess-core` and `-w @premove/web`: clean.
- `npm test -w @premove/web`: 35 pass (pool tests unchanged).
- `test-results/lab-critical.json` exists. ADR 0012 has the agreement table.
- `uvx pre-commit run --all-files`: pass. CI green on the PR.

## Docs (what this change updates)
- TSDoc on every new export.
- `packages/chess-core/README.md`: entry points for the tags. "Tags (C5)" line updated.
- `packages/chess-core/fixtures/README.md`: `move-tags.json` row, and how the real-position lines were made.
- `docs/reference/glossary.md`: error class, critical, flexible, obvious (reserved for C5b), forced, time spent, move budget, rushed critical, slow flexible. Also `docs/product/coaching-and-curriculum.md` line 35 and the C5b row in phase-c-decisions (C5b splits critical into obvious and critical).
- ADR 0012: "Follow-up (C5)" with the agreement result. The "Bad" consequence about shallow lines points to it.
- `docs/product/phase-c-decisions.md`: C5 row narrowed, C5b row added, C5 result line.
- `docs/process/issues-log.md`: close "workspaces typecheck". Log the mate-score compression for C6 (review note).

## Decisions for Shrish (plain language: options, recommendation, why)
1. Split C5. A: C5 now (engine and clock tags plus measurement), C5b next (board tags and the "add a tag" how-to). B: all eight tags in one session, about 600 lines. Recommend A. The 400 line rule, and the board tags share helper code (piece values, attackers) that fits one session.
2. Shallow lines for critical vs flexible. A: measure, as in step 8 (about 50 lab lines, one 8-minute laptop run). B: accept them by argument only. Recommend A. The argument for B is weak: a second-best move refuted only by a deeper tactic looks "normal" at 10,000 nodes but "critical" at 50,000. That is the case the tag must catch. ADR 0012 already promised this check.
   - Bar: precision and recall of "critical" at 90 % or more on unflagged moves. If it fails, C6 picks a fix, for example a full search on moves with a shallow gap of 5 or more.
3. Thresholds. Critical gap 10 points (second best is a mistake). Flexible gap under 2 points. Fast under half the move budget, slow over twice. Recommend these as v1. The measurement reports them, it does not tune them.
4. Phase when Lichess sends no `middle`. A: use ply 20, as `analysisJobs` does. B: call it opening. Recommend A. With B every analyzed move of such a game is "opening", which contradicts why it was analyzed.
5. Clock bucket time. A: time left before the move (what the player saw while thinking). B: after it. Recommend A.

## Risks and things out of scope
- Out of scope: center, hanging piece, missed capture, the how-to (C5b). Report math and minimum sample (C6). Any UI.
- Recaptures are critical by this rule but easy. Fast recaptures can inflate "rushed critical". C6 can filter them. Noted, not fixed here.
- Mate scores: win chance treats any mate as 100 or 0. A move from mate in 3 to +9 scores a small drop. Lichess handles this case apart. v1 accepts it.
- Lichess-eval moves have no lines, so criticality and time use are undefined on them. C6 must count them as missing, not as "normal".
- If the measurement fails the bar, criticality still ships, with the miss in ADR 0012. C6 decides.
- The api-client typecheck can expose real type errors in `schema.d.ts`. If it does, I stop and report.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- `typescript` ^5 as a devDependency of `packages/api-client` only. Already in the repo (chess-core, web), Apache-2.0. The new typecheck script needs it declared, not hoisted by chance.
- No new service or top-level folder.

## Review (Cowork, 2026-10-22)
Verdict: approve with changes.

Checked: the split (C5 engine and clock tags, C5b board tags) keeps both sessions near 400 lines and puts shared board helpers in one place. Every threshold is a named constant. Fixture cases carry their hand arithmetic, so the Python port can reuse them. Time spent adds the increment back, which matches how Lichess stores clocks, and the PGN fixtures check it. The shallow-lines measurement keeps the ADR 0012 promise, and node-limited searches give the same lines on any device.

Required changes:
1. Terms conflict. The glossary and `docs/product/coaching-and-curriculum.md` (line 35) define "obvious" as one move far better than the rest, and "critical" as close candidates or one only move. This plan uses "obvious" for the opposite case (several equal moves). One name per thing, so fix it this way:
   - Gap 10 or more: `critical` (only one good move). Keep.
   - Gap under 2: rename to `flexible` (several moves keep the eval). Not "obvious".
   - Else `normal`. One line: `forced`. No lines: undefined.
   - Time use v1: `rushed-critical` (as planned) and `slow-flexible` (over twice the budget where several moves were fine). Rename the constants to match.
   - "Obvious" stays reserved for C5b: a critical move that is easy to see (a recapture, the only legal moves, a check evasion). C5b then splits `critical` into `obvious` and true `critical`, which also removes the fast-recapture noise from `rushed-critical` that the plan lists as a risk.
   - Update the glossary rows (critical, flexible, obvious, forced) and line 35 of `coaching-and-curriculum.md` to these definitions in this session. Add the C5b part to the C5b row in phase-c-decisions.
2. Measurement output: report the count of reference critical moves next to precision and recall. Under 20, mark it low confidence, as in C4b.
3. Real-position fixtures: record the engine, build, node or depth limit and MultiPV for each recorded line in the fixture note, so a rerun gives the same lines.

Decisions: accept 1 A, 2 A, 4 A, 5 A. Decision 3: accept the numbers (critical gap 10, flexible gap under 2, fast under half the budget, slow over twice) with the renames in change 1.

Notes:
- The mate-score compression (mate in 3 to +9 scores a small drop) is fine for v1. Log it in the issues log for C6 so the biggest-leak card never shows a "missed mate" as a small error without a check.
