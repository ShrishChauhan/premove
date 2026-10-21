# Plan: Session C4c, two-pass in the engine pool

- Status: done
- Session: C4c
- Task: Build two-pass analysis into `web/lib/engine/pool.ts`. A 10,000 node shallow pass on every engine move. The full 50,000 node searches only on moves whose shallow win-chance drop is 1 point or more. Write ADR 0012. Confirm the time with one real end-to-end phone run.
- Branch: feat/two-pass-pool
- Date: 2026-10-22

## Context
- C4b (PR #22, merged as 2fedbee) measured two-pass in `/lab`, measure only. ADR 0011 "Follow-up (C4b)" holds the tables.
- Phone, `thibault`, Lichess evals ignored, 1,402 engine moves: the one-pass pool took 62 s to the partial report and 148 s in total.
- 10,000 nodes at threshold 1: 38 % flagged, recall blunder 99.0 %, mistake 96.8 %, inaccuracy 93.8 %. Projected 47 s partial and 107 s total. Cowork recommended this setting.
- The projection is slightly optimistic (workers do not split flagged moves perfectly). This session runs the real pool and replaces the projection with a measured time.
- This session is not in the phase-c-decisions table yet. Step 9 adds the C4c row.

## Summary of where we stopped
- C4b merged. Web Vitest 43 and chess-core Vitest 36 pass. No failing tests.
- Open: the laptop is often busy (a `claude` process). Laptop times stay a note. The phone decides.
- Open: unflagged moves keep shallow lines. C5 checks whether those lines are good enough for critical vs obvious.
- Next: this session, then C5.

## Goal
- `analyzeGames` takes an optional two-pass setting. With it, each engine move gets the shallow search first. A move whose shallow drop is at least the threshold gets the full search, on the same worker, right away.
- `/lab` analyzes with two-pass by default. A box turns it off, for a one-pass run on the same device.
- One real phone run gives the partial and total time. ADR 0012 records them.

## How it works (plain language)
- Per move, on one worker: run `analyzeMove` at 10,000 nodes. Compute the mover's win-chance drop from those evals. If the drop is 1 point or more, run `analyzeMove` again at 50,000 nodes and keep that result. Otherwise keep the shallow result.
- Per move, not two global passes. A game finishes in job order, so the partial report after 20 games works as today. The C4b projection assumed this order too.
- The flagged search reuses nothing from the shallow search except the engine hash, which already carries over between moves today.
- A failure in either search retries the whole move once on a new engine, as today.

## Steps (in order, with file paths)
1. Branch `feat/two-pass-pool` from main.
2. Tests first: create `packages/chess-core/src/win-chance.test.ts`. Move the `winChance` and `moverDrop` cases from `web/app/lab/two-pass.test.ts`. Add cases for mate 0 for both sides and the 1,000 cp clamp.
3. Create `packages/chess-core/src/win-chance.ts`:
   - `winChance(value: Eval, sideToMove: Color): number`, moved unchanged from `two-pass.ts`.
   - `moverDrop(fenBefore: string, evalBefore: Eval, evalAfter: Eval): number`. Same math as today, without the `MoveAnalysis` type, because chess-core must not import from web.
   - Export both from `packages/chess-core/src/index.ts`. Reason: the pool is production code and cannot import lab code. C5 builds its error levels on these functions.
4. Tests first: extend `web/lib/engine/pool.test.ts` with a fake engine that answers per limit:
   - Without `twoPass`, the calls and results are unchanged (existing tests stay green).
   - A move with a shallow drop under the threshold: only shallow searches run. `pass: "shallow"`.
   - A move with a drop at the threshold: shallow then full searches, in that order on one engine. The result holds the full evals. `pass: "full"`.
   - `ms` is the sum of both passes. `shallowMs` holds the shallow part.
   - Lichess moves still skip the engine and have no `pass`.
   - A failure in the full search retries the whole move once on a new engine.
   - Review change 1: with two-pass on and 21 games, `partialReady` turns true only after the 20th game finishes, including a game whose last move is flagged.
5. Change `web/lib/engine/pool.ts`:
   - `PoolOptions.twoPass?: { shallow: SearchLimit; threshold: number }`. `limit` stays the full limit.
   - Export `TWO_PASS = { shallow: { nodes: 10_000 }, threshold: 1 }` with a comment that names ADR 0012.
   - `MoveAnalysis` gains `pass?: "shallow" | "full"` (engine moves only) and `shallowMs: number` (0 without two-pass). `ms` stays the total engine time of the move. `searches` and `afterMs` describe the kept pass.
   - A new private `analyzeTwoPass(engine, job, limit, twoPass)` calls `analyzeMove` and `moverDrop`. The worker loop calls it in place of `analyzeMove`.
   - Update the `analyzeGames` TSDoc.
6. Change `web/app/lab/lab-client.tsx`:
   - Add a "Two-pass" box, ticked by default. Analyze passes `TWO_PASS` when it is ticked.
   - The run JSON adds `twoPass` (shallow nodes, threshold or null), `flaggedShare` and `shallowSeconds` (summed shallow engine time).
   - Review change 2: the JSON adds `partialFlaggedShare`, the flagged share of the first 20 games.
   - Remove the C4b experiment: the "Run two-pass experiment" button, `onExperiment`, `shallowRuns`, `passes`, the reference ref.
   - Delete `web/app/lab/two-pass.ts` and `web/app/lab/two-pass.test.ts`. The experiment stays in commit 2fedbee, as C4 did with the C2 bench.
7. Change `web/e2e/lab-run.spec.ts`: drop the experiment step. Keep the cancel check. `LAB_ONE_PASS=1` unticks the "Two-pass" box. Assert 0 failed moves and a `flaggedShare` between 0 and 1.
8. Laptop run: `LAB_BENCH=1 LAB_USER=thibault LAB_IGNORE_LICHESS=1 npx playwright test lab-run` in `web/`. Record the busiest other process first. The laptop numbers are a note.
9. Phone run by Shrish. Exact steps go in the PR body and HANDOFF.md:
   - Close any old dev server. Run `npx next dev -H <laptop Wi-Fi IP>` in `web/`.
   - Samsung F55 on the charger. Screen timeout 10 minutes or more. Start from a cool phone.
   - Open `http://<laptop Wi-Fi IP>:3000/lab`. Enter `thibault`. Tick "Ignore Lichess evals". Leave "Two-pass" ticked.
   - Fetch games, then Analyze. Copy JSON and paste it into the session.
   - One run only. The one-pass baseline is the C4b reference (62 s and 148 s, same phone, same user).
10. Docs (list below).
11. Checks: the commands under "Done means".
12. Push `feat/two-pass-pool`, open the PR, confirm CI is green, run /handoff.

## Files to create or change
- Create: `packages/chess-core/src/win-chance.ts`, `packages/chess-core/src/win-chance.test.ts`, `docs/explanation/decisions/0012-two-pass-engine-analysis.md`
- Change: `packages/chess-core/src/index.ts`, `web/lib/engine/pool.ts`, `web/lib/engine/pool.test.ts`, `web/app/lab/lab-client.tsx`, `web/e2e/lab-run.spec.ts`
- Delete: `web/app/lab/two-pass.ts`, `web/app/lab/two-pass.test.ts`
- Docs: `docs/explanation/decisions/README.md`, `docs/explanation/decisions/0011-stockfish-lite-single-engine.md`, `docs/product/phase-c-decisions.md`, `docs/product/design-notes.md`, `docs/reference/glossary.md`, `ARCHITECTURE.md` if it names the lab experiment, HANDOFF.md
- Size: about 250 hand-written lines added, about 400 lab lines deleted. The deletes are moves out of scope, not new work.

## Tests (written first for chess logic)
- `win-chance.test.ts`: the moved cases, plus mate 0 for White and Black to move, and the clamp at 1,000 cp.
- `pool.test.ts`: the six cases in step 4. Fake engines only. No real worker in Vitest.
- `lab-run.spec.ts`: the real pool in headless Chrome, skipped without `LAB_BENCH=1`.

## Done means (each check has a command and its expected result)
- `npm test --workspace packages/chess-core`: all pass, with the new win-chance tests.
- `npm test --workspace web`: all pass. The two-pass.test.ts tests leave, the new pool tests join.
- `npm run lint --workspaces` and `npm run typecheck --workspaces`: clean.
- `npm run format:check --workspaces`: clean.
- `uvx pre-commit run --all-files`: clean, gitleaks included.
- Laptop lab run (step 8): passes, 0 failed moves. Numbers in ADR 0012 as a note.
- Phone run (step 9): JSON pasted. Bar from Decision 2 A in C4b: partial 60 s or less, total 150 s or less. ADR 0012 records the result either way.
- `git diff main --stat -- web/app/lab/page.tsx`: empty. `/lab` still returns 404 in production.
- CI green on the PR.

## Docs (what this change updates: docstrings, reference, how-to, ADR, README, glossary)
- TSDoc on `winChance`, `moverDrop`, `TWO_PASS`, the new `PoolOptions` and `MoveAnalysis` fields, and the updated `analyzeGames`.
- ADR 0012, "Analyze in two passes: 10,000 nodes, then 50,000 on flagged moves". Context from ADR 0011. Options: one pass at 50,000 nodes, two-pass at 5,000 or 10,000 nodes with thresholds 1 to 5. Decision: 10,000 nodes, threshold 1. A phone table: measured partial, total, flagged share and failed moves, next to the C4b projection (47 s and 107 s) and the one-pass reference (62 s and 148 s). Laptop row as a note. Consequences: unflagged moves keep shallow lines (C5 checks them). Error recall comes from C4b, not this run.
  - Review change 3: the ADR names where the setting lives (`TWO_PASS` in `web/lib/engine/pool.ts`). A change to the shallow limit or threshold needs a new measurement like C4b, not a code edit alone.
  - Review note: one line on the warm engine hash between the shallow and full search.
- ADR 0011: a one-line pointer to ADR 0012 at the end of "Follow-up (C4b)". It stays accepted. Its 50,000 node limit is still the full search.
- ADR index: add the 0012 row.
- phase-c-decisions: add the C4c row after C4b, and a result line.
- design-notes: one dated line with the phone result.
- glossary: "Two-pass analysis" now names `analyzeGames` with `TWO_PASS`, adopted in C4c. "Reference pass" points to ADR 0011. Add "Flagged move".

## Decisions for Shrish (plain language: options, recommendation, why)
1. Where `winChance` and `moverDrop` live.
   - A: `packages/chess-core`, tests first. (Recommended: the pool needs them, lab code cannot be a production import, and C5 puts its error levels in chess-core next to them.)
   - B: `web/lib/engine/win-chance.ts`. Smaller change now, but C5 moves it again.
2. The C4b experiment in `/lab`.
   - A: remove it. It stays in commit 2fedbee. (Recommended: adoption is decided, and the experiment needs a one-pass reference mode that adds code. C4 removed the C2 bench the same way.)
   - B: keep it next to the two-pass run. More lab code to maintain, and the lab gets a third mode.
3. The phone run.
   - A: one two-pass run on a cool phone, compared with the C4b reference. (Recommended: the task asks for one run, and a reference run first would warm the phone and slow the two-pass run.)
   - B: a one-pass run and a two-pass run on the same day. A fairer pair, but the second run suffers from heat and the phone run takes about 5 minutes.
4. If the phone misses 60 s or 150 s.
   - A: record the miss in ADR 0012, keep threshold 1, and list the ADR 0011 options for a later session. (Recommended: no tuning in the same session. One task per session.)
   - B: switch to threshold 2 (projected 40 s and 95 s) in this session and rerun. Its recall still meets Decision 2 A.

## Risks and things out of scope
- The engine hash carries over from the shallow search to the full search on the same position. The full search may finish a little faster and differ slightly from a fresh 50,000 node search. C4b's reference also ran with a warm hash, so this matches how the bar was measured.
- Flagged moves take about 6 times as long as unflagged ones. One worker can hold the last flagged moves of a game, so the partial report may land a bit later than projected. The phone run measures this.
- Out of scope: error levels and tags (C5), any UI beyond `/lab`, threshold tuning, a recall check in the real pool (C4b measured recall, unit tests cover the flag logic).
- The laptop may be busy again. Its numbers are a note only.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- None

## Build notes
- Laptop CPU at about 82 % from a `claude` process. Laptop run: 148.7 s partial, 224.2 s total, 0 failed. A note only.
- Phone run (Samsung F55): 43.7 s partial, 108.3 s total, 38.3 % flagged, 42.2 % in the first 20 games, 0 failed. Fetch 9.6 s.
- `npm run typecheck --workspaces` fails on `packages/api-client`, which has no typecheck script. Checks ran per workspace.

## Accepted decisions
- 1 A, 2 A, 3 A, 4 A.

## Review (Cowork, 2026-10-22)
Verdict: approve with changes.

Checked: per-move two-pass on one worker keeps job order, so the partial report logic stays the same. `winChance` and `moverDrop` move to chess-core with tests first, so production code no longer depends on lab code and C5 builds on them. `twoPass` is optional, so existing pool tests pin the one-pass behavior. The experiment leaves `/lab` the same way the C2 bench did. One cool-phone run against the C4b reference is the right test.

Required changes:
1. Add one pool test: with two-pass on and 21 games, `partialReady` turns true only after the 20th game finishes, including a game whose last move is flagged. Flagged moves take about 6 times longer, so this is the case most likely to break.
2. The phone JSON adds `flaggedShare` for the first 20 games as well as for all games. If the partial time misses 60 s, this shows whether flagged moves cluster early.
3. ADR 0012 names where the setting lives (`TWO_PASS` in `web/lib/engine/pool.ts`) and states that changing the shallow limit or threshold needs a new measurement like C4b, not a code edit alone.

Decisions: accept all 4 as recommended (1 A, 2 A, 3 A, 4 A).

Notes:
- The warm engine hash between the shallow and full search is fine. C4b measured the same way. The ADR mentions it in one line.
