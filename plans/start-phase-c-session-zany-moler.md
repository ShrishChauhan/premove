# Session C6: move facts, criticality rates and the noise floor

- Status: in progress
- Session: C6 (split: C6 now, C6a next)
- Task: report model, part 1. Per-move facts, the rates a card shows, the minimum sample rule, and the noise-floor measurement that decides the criticality fix
- Branch: feat/report-model
- Date: 2026-10-22

## Context
- C5 found that criticality from 10,000 node lines misses the 90 % per-move bar (precision 88.6 %, recall 84.2 %). ADR 0012, "Follow-up (C5)".
- That run did not separate hash noise from depth. Cowork asked for a noise floor first: two one-pass runs on the same moves.
- Cowork also said cards show rates, not single labels. C6 judges shallow lines on those rates.
- Issues log (C5): a missed mate can grade as a small drop. The report must never show it as a small error.
- C5b: motifs are board facts. The report counts them only on inaccuracies or worse.

## Split (about 400 lines rule)
The full C6 row is about 900 lines: facts, rates, lab mode, five cards, golden report, docs. This plan splits it.
- **C6 (this plan, `feat/report-model`)**: per-move facts, the minimum sample rule, criticality rates, the lab noise mode, the measurement and its decision. About 400 lines.
- **C6a (next session, `feat/report-cards`, own plan)**: the five card data objects, the biggest-leak choice and its position, `buildReport`, and the golden report for a fixture user. It builds on the C6 facts and rates.

The C6 exit test from the session table moves to C6a. C6 has its own exit test below.

## Goal
- `moveFacts()` in `packages/chess-core` turns one analyzed move into every tag the report counts.
- `rate()` and `MIN_SAMPLE` make every card number either a share with its sample or "not enough data".
- `criticalityRates()` gives the three criticality rates a card shows.
- A lab run measures the noise floor and judges two-pass lines on those rates. ADR 0012 records the result and the decision.

## Steps (in order, with file paths)
Tests first for all chess logic (steps 2 to 5).

1. Create `feat/report-model` from main.
2. Write `packages/chess-core/fixtures/report-facts.json` by hand. Cases, each with a `note` that shows the hand check:
   - errorClass from evals. Lichess source and engine source give the same grade.
   - Missed mate: mate in 3 for the mover, then +9 pawns. `missedMate` is true and the grade is at least `mistake` (Decision 4). Mate in 3 to mate in 5 is not a missed mate.
   - Criticality: undefined for a Lichess-eval move (no lines). Engine lines give the gap label. A recapture comes back `obvious` through `splitObvious`.
   - Motifs: a hanging piece after a `good` move gives no motif. The same board after an inaccuracy gives `hangsPiece`. `missedCapture` needs a best move, so a Lichess-eval move never has it.
   - Clock: bucket and timeUse come from the game clocks. A game without clocks has neither.
   - Phase and center come from the existing tags.
   - FENs carry both kings (lesson). Check each with chess.js before use.
3. Add the `FactCase` shape to `src/test-fixtures.ts` and export `factCases`. Extend `fixtureGame` only if a case needs real FENs per ply.
4. Write `src/report-facts.test.ts` with `it.each` over `factCases`, like `board-tags.test.ts`. Run it and watch it fail.
5. Write `src/report-rates.test.ts`:
   - `rate(5, 19)` is `{ enough: false, count: 5, total: 19 }`. `rate(5, 20)` gives `share: 0.25`.
   - `criticalityRates()` on a small list of hand-built facts: moves without criticality leave every denominator. Obvious moves are not critical. Rushed-critical counts only critical moves with clock data and 30 s or more left. Slow-flexible counts only flexible moves with clock data.
6. Write `src/report-facts.ts`:
   - Type `AnalyzedMove`: `gameId`, `ply`, `source` (`engine` or `lichess`), `evalBefore`, `evalAfter`, `lines?`, `pass?`. The web pool type `MoveAnalysis` becomes `AnalyzedMove` plus its timing fields, so the eval fields have one definition.
   - Type `MoveFacts`: `gameId`, `ply`, `drop`, `errorClass`, `missedMate`, `phase`, `clockBucket?`, `criticality?`, `timeUse?`, `center`, `motifs` (`hangs-piece`, `missed-capture`).
   - `moveFacts(game, job, analysis)`. It reuses `errorClass`, `moverDrop`, `phase`, `clockBucket`, `timeLeftCs`, `criticality`, `splitObvious`, `timeUse`, `center`, `hangsPiece` and `missedCapture`. The previous move for the recapture rule is `game.moves[ply - 1]`. `job` gives `fenAfter`.
   - Motifs only when `errorClass` is not `good`.
   - `missedMate`: the mover had a mate before and has no mate after. Its grade is raised to `mistake` when the drop says less.
7. Write `src/report-rates.ts`:
   - `MIN_SAMPLE = 20` (Decision 3). TSDoc says why.
   - `rate(count, total)` returns `{ enough, count, total, share? }`. `share` is set only when `total >= MIN_SAMPLE`.
   - `criticalityRates(facts)`: `criticalShare` (critical among moves with criticality), `rushedCritical` (rushed among critical moves with clock and 30 s or more left), `slowFlexible` (slow among flexible moves with clock).
8. Export the new functions, constants and types from `src/index.ts`. Run chess-core tests, typecheck, lint, format check.
9. Change `web/lib/engine/pool.ts`: `MoveAnalysis = AnalyzedMove & { ms, searches, afterMs, shallowMs }`. No behavior change. Pool tests must pass unchanged.
10. Lab noise mode, `web/app/lab/lab-client.tsx` and `web/e2e/lab-run.spec.ts`:
    - Keep the fetched games in state, so the lab can build facts.
    - `LAB_NOISE=1`: one-pass run A, one-pass run B, then two-pass run C, all on the same moves. Each run starts fresh workers.
    - Review change 1: run A gets the jobs in normal game order. Run B gets them in reverse game order, so its workers build a different hash state on purpose. The JSON records the order of each run.
    - Per-move check (C5 style, raw `criticality`): A against B on all engine moves (the noise floor), and A against B and A against C on the moves C kept shallow.
    - Rate check: `criticalityRates` from the facts of A, B and C. C uses its kept lines, as the real report will.
    - Write `test-results/lab-noise.json`. The C5 `LAB_COMPARE` mode stays.
    - Raise the spec timeout to 60 minutes for this mode.
11. Run the measurement on a quiet laptop (Decision 5). Unit tests run after the bench, never during it (C5 lesson).
    ```
    cd web
    LAB_BENCH=1 LAB_NOISE=1 LAB_USER=thibault LAB_IGNORE_LICHESS=1 npx playwright test lab-run
    LAB_BENCH=1 LAB_NOISE=1 LAB_USER=german11 LAB_IGNORE_LICHESS=1 npx playwright test lab-run
    ```
12. Apply the bar (Decision 1), fixed before the run. For each of the 3 rates, with enough sample: two-pass passes when the C rate is within 3 percentage points of A, or within the A to B gap when that gap is larger.
    - Pass: the report uses two-pass lines as they are. No code change.
    - Fail: follow Decision 2. Chess-core does not change. The fix lives in the pool.
13. Write "Follow-up (C6): noise floor and card rates" in `docs/explanation/decisions/0012-two-pass-engine-analysis.md`: setup, job order of each run, per-move tables, rate table (A, B, C per user), verdict, run commands.
    - Review change 2: the rate table shows `total` next to each rate for A, B and C. A rate under `MIN_SAMPLE` shows "not enough data" and gets no verdict.
    - Review change 3: if A and B rates differ by more than 3 points, add one option line. Clearing the engine hash before each move makes reports repeatable for the same games. C6x measures its time cost.
14. Docs (list below). Run the root checks. Commit in steps: fixtures and tests, code, lab, docs.
15. Push `feat/report-model`, open the PR, confirm CI is green, run /handoff.

## Files to create or change
- Create: `packages/chess-core/src/report-facts.ts`, `report-facts.test.ts`, `report-rates.ts`, `report-rates.test.ts`, `fixtures/report-facts.json`.
- Change: chess-core `src/index.ts`, `src/test-fixtures.ts`, `README.md`, `fixtures/README.md`.
- Change: `web/lib/engine/pool.ts` (type only), `web/app/lab/lab-client.tsx`, `web/e2e/lab-run.spec.ts`.
- Docs: ADR 0012, `docs/product/phase-c-decisions.md`, `docs/reference/glossary.md`, `docs/how-to/add-a-tag.md`, `docs/process/issues-log.md`, `docs/process/session-log.md`.

## Tests (written first for chess logic)
- `report-facts.test.ts`: every case in `fixtures/report-facts.json` (about 20 cases).
- `report-rates.test.ts`: the minimum sample edge (19 and 20), each denominator rule of `criticalityRates`.
- Existing: chess-core 133 tests, web Vitest 35 (pool tests check the type change).
- Lab: `lab-run` with `LAB_NOISE=1` asserts that A, B and C compared more than 0 moves and that the JSON file exists.

## Done means (each check has a command and its expected result)
- `npm test -w @premove/chess-core`: all pass, about 160 tests.
- `npm test -w web`: 35 passed.
- `npm run typecheck --workspaces`: exit 0.
- `npm run lint --workspaces` and `npm run format:check --workspaces`: exit 0.
- `LAB_BENCH=1 LAB_NOISE=1 ... npx playwright test lab-run` for both users: passed, `test-results/lab-noise.json` written.
- ADR 0012 has the C6 follow-up with a pass or fail verdict on the bar from step 12.
- CI green on the PR.

## Docs (what this change updates: docstrings, reference, how-to, ADR, README, glossary)
- TSDoc on every new function, type and constant.
- ADR 0012: "Follow-up (C6)".
- `phase-c-decisions.md`: C6 result line. Split the C6 row into C6 and C6a. Missed mate rule under "Move classification and tags".
- Glossary: move facts (`MoveFacts`), analyzed move (`AnalyzedMove`), noise floor, missed mate (`missedMate`), minimum sample (`MIN_SAMPLE`).
- `add-a-tag.md`: new step. Add the tag to `moveFacts` so cards can count it.
- chess-core `README.md` entry points. `fixtures/README.md` row for `report-facts.json`.
- Issues log: close the C5 hash-noise item and the missed-mate item. Update the criticality item with the verdict.

## Decisions for Shrish (plain language: options, recommendation, why)
1. **Bar for shallow lines on rates.** Options: (A) within 3 percentage points of run A, or within the A to B noise gap if larger. (B) within the noise gap only. Recommend A. A card shows whole percents. A 3-point shift does not change its message. One noise gap from one pair of runs is itself noisy, so B alone could be too strict or too loose.
2. **If the bar fails.** Options: (A) keep two-pass lines in the report for now. Plan a pool session (C6x) that gives a full search to unflagged moves whose shallow gap is near 2 or 10 points, with a phone time measurement. (B) count criticality only on moves with full lines. Recommend A. Full lines exist mostly on moves where the user lost points, so B skews every rate toward errors. A changes the pool only. Chess-core and C6a need no change.
3. **Minimum sample.** Recommend `MIN_SAMPLE = 20` positions per rate. It matches the low-confidence line in the C5 lab check. At 20 positions one move moves a rate by 5 points. Smaller samples swing too much for a claim.
4. **Missed mate.** Options: (A) tag `missedMate` and grade the move at least `mistake`. (B) always grade it `blunder`. Recommend A. Missing a mate is a real error the cards must show, but the position often stays won. C6a's biggest-leak card shows the tag by name ("missed mate in 3"), so it never reads as a small error.
5. **Users for the run.** Recommend `thibault` (the C5 user, for comparison) and `german11` (blitz, more clock pressure, so more rushed moves). Rates are per user, so one user is thin. Each run takes about 20 minutes on the laptop.

## Risks and things out of scope
- Out of scope (C6a): five card objects, leak ranking and its position choice, self-rating questions, `buildReport`, the golden report.
- Out of scope: any pool change for the criticality fix (C6x if the bar fails). Any threshold tuning.
- Risk: A and B could match exactly if workers see the moves in the same order. Then the noise floor is 0, and the C5 disagreement is all depth. The ADR states which case happened.
- Risk: the laptop is busy (C4b, C4c). Node-limited search gives the same lines on any load, so labels hold. Times from this run are not results.
- Risk: two users give few rushed-critical moves. A rate under `MIN_SAMPLE` gets no verdict. The ADR says so.
- Risk: size. If the diff passes about 450 lines without the plan file, the lab mode moves to its own commit set and the docs shrink to the ADR and glossary.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- None

## Review (Cowork, 2026-10-22)
Verdict: approve with changes.

Checked: the split is right. C6 builds the facts and rates and settles the criticality question. C6a builds the cards on top. `moveFacts` reuses every existing tag, so no tag logic is copied. Motifs only on errors, Lichess-eval moves left out of criticality denominators, and the missed-mate rule all match the C5 and C5b answers. The bar is fixed before the run. `MoveAnalysis` reuses `AnalyzedMove`, so the eval fields have one definition.

Required changes:
1. Make the noise runs differ on purpose. Fresh workers that get the moves in the same order can rebuild the same hash state, which gives a noise floor of 0 by accident. Run B gets the jobs in reverse game order (and run A in normal order). Record the order of each run in the JSON and the ADR.
2. The rate table in the ADR shows the sample size (`total`) next to each rate for A, B and C. A rate under `MIN_SAMPLE` shows "not enough data" and gets no verdict.
3. If the noise floor is large (A and B rates more than 3 points apart), add one line to the ADR options: clearing the engine hash before each move makes reports repeatable for the same games. Measure its time cost in the C6x session, not here.

Decisions: accept all 5 as recommended (1 A, 2 A, 3 A, 4 A, 5 A).

Notes:
- The two laptop runs take about 40 minutes in total. Close other Claude windows first, and keep the laptop awake (see Cowork's note to Shrish).
