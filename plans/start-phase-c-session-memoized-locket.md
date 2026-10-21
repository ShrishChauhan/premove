# Plan: Session C4b, two-pass experiment

- Status: in progress (steps 1 to 5 and 7 to 9 done, step 6 phone run pending)
- Session: C4b
- Task: Measure the two-pass idea on the phone and the laptop. A shallow pass on every engine move, then 50,000 nodes only where the win chance drops. Report time, share flagged and error recall.
- Branch: feat/engine-two-pass
- Date: 2026-10-22

## Context
- C4 (PR #21, merged as 14ea453) built the engine pool. Each engine move gets a MultiPV 2 search before the move. 51 % also need a MultiPV 1 search after it.
- Phone, `german11`, 699 engine moves: 43 s to the partial report, 88 s total. Scaled to about 1,450 moves: about 90 s and 180 s. The budget is 60 s and 150 s (ADR 0011 follow-up).
- The C4 size rule moved the two-pass experiment here (C4 plan steps 8 to 10, issues log). C4b runs before C5, because C5 tags depend on which evals the pool produces.
- This session measures only. Adopting two-pass in the pool is a later session with its own ADR.

## Summary of where we stopped
- C4 merged. Tests green. No failing tests.
- Open: phone time misses the budget for users with about 1,450 engine moves.
- Open: the laptop run (325 s) had 2 of 4 cores busy. Not a speed result.
- Next: this experiment, then C5.

## Goal
- `/lab` runs the 50,000 node pass (the reference), then shallow passes at 5,000 and 10,000 nodes on the same moves.
- A pure function projects the two-pass time and measures recall against the reference, for several flag thresholds.
- The table for phone and laptop goes into ADR 0011 and phase-c-decisions.

## How the experiment works (plain language)
- The real two-pass would run per move: a shallow search (plus the shallow after-move search when needed). If the shallow win-chance drop is at or above a threshold, the move is flagged and gets the full 50,000 node searches.
- Unflagged moves count as "no error". So a threshold must stay below the inaccuracy level, or the shallow pass alone would grade errors.
- Each move's engine time is measured in both runs. So the two-pass time is projected, with no third run:
  - projected total = shallow wall time + reference wall time x (reference ms of flagged moves / reference ms of all moves).
  - projected partial = the same formula on the moves of the first 20 games, with the partial times.
- Recall = reference errors that the shallow pass flagged / all reference errors. Reported at three levels.
- Win chance, 0 to 100, from White's view: 50 + 50 x (2 / (1 + exp(-0.00368208 x cp)) - 1). This is the published Lichess formula, written from the formula. Mate for White is 100, mate for Black is 0. Mate 0 means the side to move is mated.
- Error levels, as drops in the mover's win chance: inaccuracy or worse 5 points, mistake or worse 10, blunder 15. These are the Lichess levels (0.1, 0.2, 0.3 on its -1 to 1 scale). The C4 plan wrote 0.1 and 0.3 without a scale. This plan fixes the scale to the glossary's 0 to 100. Provisional: C5 sets the real levels.
- Flag thresholds tested: 1, 2, 3 and 5 points.

## Steps (in order, with file paths)
1. `git checkout main && git pull`, then `git checkout -b feat/engine-two-pass`. First commit: this plan.
2. Tests first: `web/app/lab/two-pass.test.ts` (cases under Tests). Then `web/app/lab/two-pass.ts`:
   - `winChance(eval: Eval, sideToMove: "white" | "black"): number`. White's view, 0 to 100. `sideToMove` only resolves mate 0.
   - `moverDrop(job: AnalysisJob, analysis: MoveAnalysis): number`. The drop in the mover's win chance. The mover is the side to move in `job.fenBefore`. The eval after uses the other side to move.
   - `ERROR_LEVELS = { inaccuracy: 5, mistake: 10, blunder: 15 }` and `FLAG_THRESHOLDS = [1, 2, 3, 5]`.
   - `simulateTwoPass({ jobs, shallow, reference, threshold })`. `shallow` and `reference` are `{ analyses, partialSeconds, totalSeconds }`. It pairs analyses by `gameId` and `ply` and uses engine moves only. Returns `{ threshold, flaggedShare, recall: { inaccuracy, mistake, blunder }, errors: { inaccuracy, mistake, blunder }, projectedPartialSeconds, projectedTotalSeconds }`.
   - The partial subset is the moves of the first `PARTIAL_REPORT_GAMES` game ids in job order, as in `pool.ts`.
   - Recall is `null` when the reference has no error at that level.
   - Review change 1: each row also has `lowConfidence: { inaccuracy, mistake, blunder }`. A level is low confidence when the reference has fewer than `MIN_CONFIDENT_ERRORS = 20` errors at it.
3. `web/app/lab/lab-client.tsx`:
   - Extract the body of `onAnalyze` into `runPool(limit, jobs)`. It returns analyses, load time, partial and total seconds, failed count. "Analyze" calls it with 50,000 nodes and keeps the analyses as the reference.
   - Add an "Ignore Lichess evals" checkbox. When ticked, the jobs lose their `lichess` field, so every move goes to the engine. This reaches the 1,450 move worst case with a real user (Decision 1).
   - Add a "Run two-pass experiment" button, enabled after a finished Analyze. It runs `runPool` at 5,000 and then 10,000 nodes. Then it calls `simulateTwoPass` for each shallow limit and each threshold.
   - Report JSON gains `ignoreLichess`, `shallowRuns` (limit, load, partial, total seconds, second-search share, failed) and `twoPass` (one row per limit and threshold).
   - Status ends with `done: two-pass`. Cancel works during the experiment too.
   - Review change 2: JSON field `passes` lists every pass in run order: `{ order, nodes, startSeconds, seconds }`. `startSeconds` counts from the first pass. Heat makes later passes slower, so the order is part of the result.
4. `web/e2e/lab-run.spec.ts`: after the full Analyze run, click "Run two-pass experiment" and wait for `done: two-pass`. `LAB_IGNORE_LICHESS=1` ticks the checkbox. The JSON is still written on failure. Test timeout rises to 45 minutes. Assert: 8 `twoPass` rows, no failed moves.
5. Laptop run. First check the laptop is quiet: `Get-Process | Sort-Object CPU -Descending | Select-Object -First 5`. Record the top process. Then in `web/`: `$env:LAB_BENCH=1; $env:LAB_USER="<user>"; $env:LAB_IGNORE_LICHESS=1; npx playwright test lab-run`. Copy `web/test-results/lab-run.json` numbers into the docs.
6. Phone run by Shrish. Exact steps go in the PR body and HANDOFF.md:
   - `npx next dev -H <laptop Wi-Fi IP>` in `web/`. Open `http://<laptop Wi-Fi IP>:3000/lab` on the Samsung F55. Keep the screen on.
   - Enter the user, tick "Ignore Lichess evals", Fetch games, Analyze, then Run two-pass experiment.
   - Copy JSON and paste it into the session.
   - Review change 3: close any old dev server first. Use `thibault` with "Ignore Lichess evals" ticked. Phone on the charger. Screen timeout 10 minutes or more.
7. Docs (list below). Record both tables.
8. Checks: the commands under "Done means".
9. Push `feat/engine-two-pass`, open the PR, confirm CI is green, run /handoff.

## Files to create or change
- Create: `web/app/lab/two-pass.ts`, `web/app/lab/two-pass.test.ts`
- Change: `web/app/lab/lab-client.tsx`, `web/e2e/lab-run.spec.ts`
- Docs: listed under Docs
- No change to `web/lib/engine/pool.ts` or chess-core. The shallow pass reuses `analyzeGames` with a smaller `SearchLimit`.
- Size estimate: about 330 hand-written lines (two-pass 90, tests 130, lab 80, spec 30) plus about 60 doc lines.

## Tests (written first for chess logic)
- `two-pass.test.ts`, with hand-made `AnalysisJob` and `MoveAnalysis` lists (no engine, no Worker):
  - `winChance`: 0 cp is 50. +300 cp and -300 cp are symmetric around 50 (about 75.1 and 24.9). Mate 3 is 100, mate -3 is 0. Mate 0 with White to move is 0, with Black to move is 100.
  - `moverDrop`: for a White move and a Black move, the drop has the right sign. A move that mates gives no drop.
  - `simulateTwoPass`:
    - Threshold 0 flags every move. Recall is 1 and projected total equals shallow total plus reference total.
    - A shallow pass that misses one blunder gives blunder recall below 1, with the exact value.
    - Flagged share and projected times on a 4-move case with known ms.
    - Projected partial uses only moves of the first 20 games (a 21-game case).
    - Lichess-source analyses are ignored. Recall is `null` with no reference errors.
- Existing tests stay green: `pool.test.ts`, `uci.test.ts`, chess-core.

## Done means (each check has a command and its expected result)
- `npm test -w @premove/web`: all pass, including `two-pass.test.ts`.
- `npm test -w @premove/chess-core`: all pass, unchanged.
- `npm run lint -w @premove/web`, `npm run typecheck -w @premove/web`, `npm run format:check -w @premove/web`: clean.
- `uvx pre-commit run --all-files`: passes, gitleaks included.
- Laptop: `LAB_BENCH=1 npx playwright test lab-run` passes. JSON has 8 `twoPass` rows and `failed: 0` in every run.
- Phone (Shrish): JSON with the same fields. Both tables in ADR 0011.
- `git diff main --stat -- web/app/lab/page.tsx`: empty. `/lab` still returns 404 in production.
- CI green on the PR.

## Docs (what this change updates: docstrings, reference, how-to, ADR, README, glossary)
- TSDoc on every new export (lint enforces it).
- ADR 0011: a "Follow-up (C4b)" section. One table per device: shallow limit, threshold, flagged share, recall at 3 levels, projected partial and total seconds. Plus the reference times and move count. State that the time is a projection. Show the error count next to each recall and mark levels under 20 errors "low confidence". State the pass order and that heat slows later passes. If no threshold meets Decision 2 A, say so and list the options from the Review notes.
- `docs/product/phase-c-decisions.md`: add the C4b row to the session table. One result line in the Engine section.
- `docs/product/design-notes.md`: one dated line with the result and the recommendation.
- `docs/reference/glossary.md`: "Two-pass analysis" (shallow pass on every move, full search on flagged moves) and "Reference pass" (the 50,000 node run the experiment compares against).
- `docs/process/issues-log.md`: line 70 (C4b before C5) set to answered.
- No new ADR. Adoption gets its own ADR in a later session.

## Decisions for Shrish (plain language: options, recommendation, why)
1. Which moves to measure.
   - A: `german11` as in C4, Lichess evals used. About 700 engine moves. Comparable with C4, but far from the 1,450 worst case.
   - B: `german11` with "Ignore Lichess evals". About 790 moves.
   - C: `thibault` with "Ignore Lichess evals". About 1,430 moves from the middlegame (ADR 0011 count). (Recommended: it measures the real worst case instead of scaling. The ignore box costs about 5 lines.)
2. Pass bar for the later adoption session. The numbers decide, this session only reports.
   - A: on the phone, projected partial 60 s or less and total 150 s or less, with blunder recall 98 % or more, mistake 95 % or more, inaccuracy 90 % or more. (Recommended: blunders and mistakes drive the biggest-leak card. Missed small inaccuracies cost little.)
   - B: the same times with 95 % recall at every level. Simpler, but stricter on inaccuracies than the report needs.
3. Projection or a real end-to-end run.
   - A: project from the two runs, as the C4 Review accepted. (Recommended: no pool change in a measure-only session. The adoption session runs the real pool and confirms the time.)
   - B: add a two-pass mode to `pool.ts` now and run it end to end. More exact time, but it builds the adoption before the decision.

## Risks and things out of scope
- Out of scope: changing `pool.ts`, adopting two-pass, classification and tags (C5). `winChance` stays provisional lab code. C5 writes the real one in chess-core.
- The projection is slightly optimistic. Workers do not split flagged moves perfectly. The ADR says so.
- The reference is 50,000 nodes, not the truth. ADR 0011 found 28 to 30 % of its top evals more than 50 cp from depth 18. Recall measures agreement with what the pool produces today.
- Unflagged moves keep shallow lines. C5's critical vs obvious tag needs MultiPV 2 lines on every move. Shallow lines may tag it wrongly. C5 must decide whether shallow lines are good enough. The ADR notes this.
- A threshold above 5 points would let the shallow pass grade inaccuracies by itself. The tested thresholds stay at 5 or below for that reason.
- The phone run takes about 4 to 6 minutes for 1,430 moves (reference plus two shallow runs). The screen must stay on. A locked screen pauses the workers.
- Laptop CPU contention may return. Step 5 records the busiest process. A busy laptop makes the laptop table a note, and the phone decides.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- None

## Build notes
- Laptop busy again: a `claude` process used about 0.8 core and Chrome about 0.45. The laptop table is a note.
- Laptop, `thibault`, 1,402 engine moves: reference 118 s partial, 253 s total. 10,000 nodes at threshold 2: 31 % flagged, recall 92 / 97 / 98 %, projected 68 s and 138 s.
- Phone run not done in the build session. Shrish runs it from the PR body before merge.

## Accepted decisions
- 1 C (`thibault`, Lichess evals ignored), 2 A, 3 A.

## Review (Cowork, 2026-10-22)
Verdict: approve with changes.

Checked: measure-only scope is right, with no pool change before a decision. The error levels are now on one scale: 5, 10 and 15 win-chance points on 0 to 100 equal the Lichess 0.1, 0.2 and 0.3 on its -1 to 1 scale. That fixes the C4 plan's unscaled numbers. Thresholds stay at or below 5 points, so the shallow pass never grades errors alone. The projection uses measured per-move times and states that it is slightly optimistic. Tests come first, with hand-made jobs and no Worker.

Required changes:
1. Recall needs its sample size. Report the reference error count next to each recall value. When a level has fewer than 20 reference errors, mark that recall "low confidence" in the JSON and the ADR table. A 98 % blunder bar means little on 12 blunders.
2. Phone heat: three passes back to back warm the phone, and later passes run slower. Record the run order and the time of each pass in the JSON. The ADR states the order and that heat makes later passes look slower. No code for cool-down pauses.
3. Phone steps in the PR body: start from a closed old server, use `thibault` with "Ignore Lichess evals" ticked (Decision 1 C), phone on charger, screen timeout 10 minutes or more.

Decisions: accept all 3 as recommended (1 C, 2 A, 3 A).

Notes:
- If no tested threshold meets Decision 2 A on the phone, the ADR says so plainly and lists the options for the adoption session: a lower node limit for the reference, fewer games in the partial report, or a smaller MultiPV on the before search. No choice in this session.
