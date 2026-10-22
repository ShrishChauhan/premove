# Plan: Session C7a, the report flow without visual design

- Status: done (phone run in step 9 pending, by review change 3)
- Session: C7a
- Task: The report flow on plain screens: fetch, analyze (pool, two-pass), partial report, full report, cancel, IndexedDB, error states. Shallow lines on Lichess-eval moves.
- Branch: `feat/report-flow` (part 1), `feat/report-flow-ui` stacked on it (part 2, see Decision 2)
- Date: 2026-10-22

## Context
- C6a gave `buildReport` (`packages/chess-core/src/report.ts`). C4c gave the two-pass pool (`web/lib/engine/pool.ts`). Only `/lab` connects them, and `/lab` is a dev tool.
- C6b (design) is paused. C7a builds the flow and its states now, so C7 and C8 only add the design.
- Issues log (C6a and the Cowork C6a review): Lichess-eval moves have no lines, so they get no criticality. `thibault` has 1,222 Lichess moves and 180 engine moves. Sharp area and rushed critical then say "not enough data".
- Fix from the issues log: one 10,000 node MultiPV 2 search before each Lichess-eval move. The move keeps the Lichess evals. The lines give its criticality.

## HANDOFF summary
- C6a is done: `buildReport`, five cards, the golden report. PRs #27 and #29 are merged (`git log` shows a65f086 on main).
- No failing tests at the last handoff.
- Open: Lichess-eval moves leave criticality rates thin. Cowork asked C7 to decide, with a phone time check.
- Uncommitted on main: Cowork doc edits (issues log, design notes, design approach, phase C row) and two new files (`design-brief.md`, `design-research.md`).
- Next step: this session, C7a.

## Goal
- A plain `/report` page runs the whole flow in the browser and shows each state. Playwright with a mocked Lichess response reaches a full report object and each error state. A reload keeps the report.
- Lichess-eval moves get shallow lines, so their criticality counts in the report.

## Steps (in order, with file paths)

### Part 1: `feat/report-flow` (pool, fetch, flow logic)
1. `git switch -c feat/report-flow` from main, with the doc edits in the working tree. First commit: the four changed docs plus `docs/product/design-brief.md` and `docs/product/design-research.md` (Decision 1).
2. Own commit: `git mv web/app/lab/games.ts web/lib/lichess/games.ts`. Fix the lab import. Lesson: renames go in their own commit.
3. Tests first, `web/lib/engine/pool.test.ts`, new cases for the option `lichessLines`:
   - With `lichessLines`, a Lichess move gets one MultiPV 2 search before the move at that limit. It keeps the Lichess evals, gains `lines`, keeps `source: "lichess"`, and has `searches: 1`.
   - Without the option, Lichess moves skip the engine (existing test stays).
   - A Lichess move whose line search fails twice keeps its evals without lines. It is not in `failed`.
   - Lichess moves with lines count as done only after the search, so `partialReady` waits for them.
   - `onAnalysis` gets every analysis once, Lichess moves included.
4. `web/lib/engine/pool.ts`:
   - `PoolOptions.lichessLines?: SearchLimit`: the limit for lines on Lichess-eval moves. Without it, those moves skip the engine as now.
   - `PoolOptions.onAnalysis?: (analysis: MoveAnalysis) => void`. The flow needs the analyses done so far for the partial report.
   - With `lichessLines`, Lichess jobs go into the queue in job order. The worker runs `engine.analyze(fenBefore, lichessLines, 2)` and merges the lines into `fromLichess(...)`.
   - `FULL_LIMIT = { nodes: 50_000 }` moves here from the lab (ADR 0011). Its TSDoc names the ADR.
5. `web/lib/engine/worker-engine.ts`: export `ENGINE_URL` (moved from the lab). `web/app/lab/lab-client.tsx` imports both constants and gets a checkbox "Lines on Lichess moves" (default on). Shrish uses it for the phone run (step 9).
6. `web/lib/lichess/games.ts`: `fetchGames(username, { signal })`. An abort rethrows the `AbortError`, so cancel during the fetch works. Other failures keep the current kinds.
7. Tests first, `web/lib/report/run-report.test.ts` (fake fetch, fake engine as in `pool.test.ts`):
   - Updates go fetching, then analyzing with progress, then a partial report, then done with the full report.
   - The partial report uses only games whose moves are all done, once the first 20 games are done.
   - Error kinds: 404 gives `unknown-user`. 429 gives `rate-limited`. Other HTTP gives `lichess-error`. A network failure gives `offline` when `isOnline()` is false, else `network`. No games for the user, or no jobs, gives `no-games`. An engine that fails to start gives `engine-failed`.
   - Abort during the fetch and during analysis both end as `cancelled`. No update comes after it.
8. `web/lib/report/run-report.ts`: `runReport(username, deps)`. `deps` holds `fetchGames`, `createEngine`, `size`, `isOnline`, `signal` and `onUpdate`. It returns the final state. Types:
   - `ReportState`: `fetching`, `analyzing` (progress, optional partial report), `done` (report, failed move count), `error` (kind), `cancelled`.
   - It calls `analyzeGames` with `FULL_LIMIT`, `TWO_PASS` and `lichessLines: TWO_PASS.shallow`. It calls `buildReport` once for the partial report and once at the end.
9. Phone time check (Shrish, about 10 minutes). Run `/lab` on the Samsung phone with `thibault`, Lichess evals kept, two-pass on, lines on, then lines off. Record partial and total times in ADR 0012, "Follow-up (C7a)". Bar: partial under 60 s and total under 150 s from Analyze.
10. Docs for part 1 (see Docs). Run the checks in Done means. Push, open PR 1, confirm CI is green.

### Part 2: `feat/report-flow-ui` (storage, page, e2e)
11. `git switch -c feat/report-flow-ui` from `feat/report-flow`.
12. `web/lib/report/store.ts`: raw IndexedDB, no library. Database `premove`, store `reports`, key: the lowercase username. Record: `{ version: 1, username, kind: "partial" | "full", savedAt, report }`.
    - `saveReport(record)` returns false on any failure. `loadReport(username)` returns undefined on any failure or on another `version`.
    - Unit test only the pure part: `reportKey(username)` and the version check (`isCurrent`). jsdom has no IndexedDB, and a fake IndexedDB would be a new dependency. Playwright covers the real storage.
13. `web/app/report/page.tsx` and `web/app/report/report-client.tsx`. Plain HTML, no styling beyond the existing layout:
    - Form: label "Lichess username", button "Analyze". Submit sets `?user=<name>` with `router.replace`.
    - Buttons: "Cancel" while running.
    - `data-testid="report-status"`: the state and progress, for example "Analyzing 120 of 700 moves, 5 of 25 games".
    - `data-testid="report-partial-at"`: "Partial report after N of M moves". It stays after the full report, so a test can see that the partial step happened.
    - `role="alert"`: one sentence per error kind (table below).
    - `data-testid="report-kind"` (partial or full) and `data-testid="report-json"` (the `Report` as JSON in a `pre`).
    - On load with `?user=`, the page reads the stored report and shows it with "Saved on this device". A save failure shows "Not saved on this device".
    - The partial report is saved too. A reload during analysis shows it, and "Analyze" starts again.
14. `web/e2e/report-flow.spec.ts`. `page.route` mocks `https://lichess.org/api/games/user/**` with the first 25 lines of `packages/chess-core/fixtures/lichess-50.ndjson` (`thibault`). The reply sends `access-control-allow-origin: *`. The real engine runs.
    - Full flow: partial-at text appears, then kind "full". The JSON has 25 or fewer games, `lichessMoves > 0`, and a criticality rate with a sample from Lichess moves.
    - Reload: `page.reload()` shows kind "full" and the same JSON.
    - Errors: 404, 429, 500, an empty 200 body, `route.abort()`, and `context.setOffline(true)`. Each shows its message.
    - Cancel: Analyze, wait for progress, Cancel, status "Cancelled".
    - Timeout 3 minutes for the full flow. Measure the local time and write it in the PR.
15. Docs for part 2. Run the checks. Push, open PR 2 (base `feat/report-flow`), confirm CI is green.
16. Run /handoff on `feat/report-flow-ui`, before merge review.

Error messages (STE-lite):

| Kind | Message |
|---|---|
| `unknown-user` | No Lichess player has this username. |
| `no-games` | This player has no finished standard games to analyze. |
| `rate-limited` | Lichess is limiting requests. Try again in one minute. |
| `offline` | You are offline. Connect to the internet and try again. |
| `network` | Lichess did not answer. Try again. |
| `lichess-error` | Lichess sent an error. Try again later. |
| `engine-failed` | The chess engine stopped. Reload the page and try again. |

## Files to create or change
- Part 1: `web/lib/engine/pool.ts`, `pool.test.ts`, `worker-engine.ts`. `web/lib/lichess/games.ts` (moved). `web/lib/report/run-report.ts`, `run-report.test.ts`. `web/app/lab/lab-client.tsx`. Docs below.
- Part 2: `web/lib/report/store.ts`, `store.test.ts`. `web/app/report/page.tsx`, `report-client.tsx`. `web/e2e/report-flow.spec.ts`. Docs below.
- Size estimate, hand-written, without the plan and moved docs: part 1 about 350 lines (code 170, tests 180). Part 2 about 380 lines (code 220, e2e and tests 160).

## Tests (written first for chess logic)
- Pool and flow logic are tests first (steps 3 and 7), with the fake engine pattern from `pool.test.ts`.
- `packages/chess-core/src/report-facts.test.ts`: one new case. A Lichess-eval move with lines gets a criticality. `moveFacts` already reads `lines` for any source, so this pins the behavior, no code change.
- Playwright: `web/e2e/report-flow.spec.ts` (step 14). It runs in the CI e2e job with the production build.

## Done means (each check has a command and its expected result)
- `npm test -w @premove/web`: all pass, about 35 plus the new cases.
- `npm test -w @premove/chess-core`: 186 passed, 1 skipped.
- `npm run typecheck -w @premove/web`, `npm run lint -w @premove/web`, `npm run format:check -w @premove/web`: exit 0.
- Part 2: `docker compose up -d`, `npm run build -w @premove/web`, `npm run e2e -w @premove/web`: the report-flow spec passes, the lab spec skips.
- `uvx pre-commit run --all-files`: pass (gitleaks, Vale warnings only).
- Phone run (step 9): partial under 60 s and total under 150 s with lines on, recorded in ADR 0012.
- CI green on both PRs.

## Docs (what this change updates: docstrings, reference, how-to, ADR, README, glossary)
- TSDoc on every new export (`lichessLines`, `onAnalysis`, `FULL_LIMIT`, `ENGINE_URL`, `runReport`, `ReportState`, `saveReport`, `loadReport`, the page components).
- ADR 0012: "Follow-up (C7a): lines on Lichess-eval moves" with the phone table.
- `ARCHITECTURE.md`: code map rows for `web/lib/report/` and `web/lib/lichess/`. Instant report flow step 3 says Lichess moves get shallow lines. Step 5 names `/report` and IndexedDB.
- `web/README.md`: entry points `app/report/`, `lib/report/`, `lib/lichess/`.
- `docs/product/phase-c-decisions.md`: a "C7a result" line under Engine.
- `docs/reference/glossary.md`: "partial report" if it is missing.
- Issues log: close the two Lichess-eval items with the result.

## Decisions for Shrish (plain language: options, recommendation, why)
1. Where the doc edits go. A: first commit on `feat/report-flow`. B: a commit on local main. Recommend A. Main only gets work through PRs, and a local main commit would diverge from `origin/main` after the squash merge.
2. Split. A: two stacked PRs (part 1 logic, part 2 storage, page and e2e). B: one PR of about 730 lines. Recommend A. Each part stays under 400 lines. Merge order: #1 first, then merge main into part 2 (no force-push), as with C6a.
3. Lines on Lichess-eval moves. A: on in the report, with a phone check in this session. B: on, phone check later. C: off, keep thin rates. Recommend A. Rough cost for `thibault`: 1,222 searches at about 65 ms on 4 phone workers, about 20 s more. The phone decides.
4. What IndexedDB keeps. A: the report only. B: the report plus games and analyses, so a later self-rating can rebuild it. Recommend A. C7 adds the self-rating taps before the analysis ends, so B is a later need.
5. Where the plain flow lives. A: a new `/report` page, the landing page stays. B: on `/`. Recommend A. C7 builds the landing page to the design and moves the form there.

## Risks and things out of scope
- CI time: the e2e full flow runs about 700 real searches on the CI runner. If it passes 3 minutes, cut the mock to 21 games (one game past the partial point).
- Hash noise (ADR 0012, C6): the same games can give slightly different rates between runs. The reload test compares the stored JSON, not a second run.
- Lichess-eval moves now count in criticality denominators, and their motifs use the engine best move. The golden report in chess-core does not change: its analyses file has no lines on Lichess moves.
- IndexedDB can be off (private windows, blocked storage). The flow still shows the report, with "Not saved on this device".
- Out of scope: visual design, the self-rating taps, username format checks, the landing page (all C7). Report cards, the board and the share PNG (C8). Deleting `/lab`.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- None. IndexedDB is a browser API. New folders are inside `web/` (`web/lib/report/`, `web/lib/lichess/`, `web/app/report/`).

## Review (Cowork, 2026-10-22)
Verdict: approve with changes.

Checked: the flow logic (`runReport`) is pure and tested with fake fetch and fake engine. Error kinds map to plain STE messages. IndexedDB failures never break the report. The e2e test mocks Lichess and runs the real engine, so it proves the whole path. New folders stay inside `web/`. Lichess-eval moves keep their evals and only gain lines, so ADR 0012 still holds for engine moves.

Required changes:
1. Do not let the Lichess-line searches delay the partial report. Queue them after all engine moves (not in job order). A Lichess move counts as done for `partialReady` when its evals exist, as today. Its lines arrive later, and the full report uses them. The partial report then has the same timing as C4c (43.7 s on the phone), and lines only add to the total time. Change the pool test "partialReady waits for them" to "partialReady does not wait for Lichess lines".
2. Stacked PRs: the C6a merge closed the second PR when the first branch was deleted. This time HANDOFF.md says: merge PR 1 with `gh pr merge <n> --squash` (no `--delete-branch`), then `gh pr edit <n2> --base main`, merge main into `feat/report-flow-ui`, wait for green CI, then merge PR 2 and delete both branches.
3. Phone check (step 9): Shrish is busy. Run the laptop measurement and record it. Mark the phone row "pending" in ADR 0012 and keep the steps in the PR body. The merge does not wait for it. With change 1, only the total time can grow (about 20 s on top of 108 s, still under 150 s).

Decisions: accept all 5 as recommended (1 A, 2 A, 3 A, 4 A, 5 A).

Notes:
- `?user=` holds a public Lichess username. That is fine. Do not put anything else in the URL.
