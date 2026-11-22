# Phase E wrap-up

- Status: in progress, last finished step 3 (steps 7 to 12 done, steps 4 to 6 wait for 3 GB free RAM)
- Session: E wrap-up (after E7)
- Task: Check both Phase E exit tests, fix the gaps they find, close Phase E in the docs.
- Branch: feat/phase-e-wrap-up
- Date: 2026-11-22

## Context
- E0 to E8 are merged. E3 was skipped by decision 4. PRs #64 and #65 are on main (58b8e53).
- `docs/product/phase-e-decisions.md` names two exit tests. Nobody has run them yet.
  - Exit test 1: each model card shows model and baseline on the same frozen test split, with a reproduce command.
  - Exit test 2: a new developer reruns one experiment from `ml/README.md` alone.
- Some docs went stale during E2b to E7. Examples: the `ml/` row in `ARCHITECTURE.md` lists modules up to E4 only. `ml/README.md` still says "Later sessions add notebooks/", but E3 was skipped. The roadmap does not mark Phase E done.
- 27 issues-log lines from Phase E are still "open". Some are settled, others belong to Phase D or later.

## Goal
- Both exit tests pass, with evidence in `phase-e-decisions.md`.
- Every Phase E doc states the final state. Every open Phase E issue is closed or carried to a named phase.
- No model, feature or product code changes.

## Docker
- No step needs Docker. MLflow uses SQLite in `ml/mlruns/`. The ML commands use no Postgres or Valkey. Shrish can keep the Claude desktop app closed or open as usual.

## Steps (in order, with file paths)
1. Create `feat/phase-e-wrap-up` from main.
2. Exit test 1 audit (read only). For each card in `ml/model-cards/` (theme-classifier, think-time, blunder-risk, coach-eval), check four things:
   - Results on the test split for the model.
   - Results for each baseline on the same test split.
   - A Reproduce section whose commands exist in the code. Check each subcommand with `uv run --package premove-ml python -m premove_ml.<module> --help`.
   - The commit or MLflow run id behind the numbers.
   - `dump-positions.md` is a data card. Check only its Reproduce section and its manifest citation.
   - Write the result as a table: card, model, baselines, test split, reproduce, run id, pass or gap.
3. Fix each gap from step 2 in the card itself. Fix wording or commands only, never numbers. A gap that needs a rerun goes to the issues log as carried, not fixed here.
4. Exit test 2 dry run. Use the theme rules experiment. It is the only one that needs no Kaggle output.
   - `git worktree add <scratchpad>/e-exit main` in the session scratchpad.
   - In the worktree, follow `ml/README.md` word for word, from Install through "Score the theme rules":
     - `uv sync`
     - `uv run --package premove-ml python -m premove_ml.puzzles` (downloads about 307 MB, about 5 minutes at the Lichess cap)
     - `uv run --package premove-ml python -m premove_ml.theme_eval --limit 20000`
   - Run the same `theme_eval --limit 20000` in the main checkout on the October data.
   - Compare: row count and sha256 against `ml/data/puzzles/manifest.json`, and the F1 table of both runs.
   - Write down each place where the README was not enough on its own.
   - Expected finding: Lichess updates the puzzle file monthly. A new download is a newer snapshot, so counts and F1 can differ a little. The README does not say this.
   - Print counts and F1 only. No puzzle rows.
5. Fix the README gaps from step 4 in `ml/README.md`. Add a short "Data snapshot" note. The cards cite the October sha256 in the manifest. A fresh download gets the current month. Numbers then differ slightly, and this is expected.
6. Remove the worktree: `git worktree remove <scratchpad>/e-exit`. Delete its `ml/data/` with it, about 1 GB with the Parquet.
7. Stale docs:
   - `ml/README.md` layout: drop "Later sessions add notebooks/". Update the `src/premove_ml/` row to name the E2b to E7 modules.
   - `ARCHITECTURE.md` `ml/` row: add theme_lgbm, think_lines, think_time, blunder_labels, blunder_risk, onnx_export, hand_check, coach_eval with one entry point each. Check the worker row names ONNX serving (ADR 0014). Add it if missing.
   - `docs/product/ml-plan.md` "Sequence": add one dated line per item. Done, or skipped for item 2's CNN (decision 4).
   - `docs/product/roadmap.md` Phase E heading: mark done on the merge date, as Phase B is.
   - `docs/product/phase-e-decisions.md`: add an "Exit check" section with the step 2 table and the step 4 result. Add a "Carried to later phases" list (step 8). Fix the old Vale warnings at lines 61, 105 and 107 (issues 143, 150).
8. Issues log triage in `docs/process/issues-log.md`. Change the status of each of the 27 open Phase E lines. Do not add rows.
   - `closed`: PR size notes for merged PRs (118, 119, 133, 147, 157). MLflow HEAD notes the cards already state (149, 155). Vale warnings fixed in step 7 (143, 150). Questions answered by later sessions (139 by E8, 120 by E2b).
   - `carried: Phase D`: facts engine depth (173, 177), claim types for reasoning (178), think-time class vs model (145), run file rewrite (174).
   - `carried: Phase F`: worker cost on the Oracle VM (165), Groq limits (170).
   - `carried: later`: pin rounds (140), wider hand check (138, 160), no-clock fast moves (154), bootstrap gap (153), seconds-scale objective (146), opset 15 (159), uv sync installs all members (117), judge misses (180).
   - The same list goes into "Carried to later phases" in step 7, with one line each.
9. Add the three HANDOFF follow-ups (facts depth, reasoning claim types, audit grouping) to the carried list. Do not create D-phase tasks.
10. Checks: `uvx pre-commit run --all-files` (runs Vale and Markdown checks as CI does, gitleaks included). `uv run pytest ml/tests -q`. Expected: 320 passed, no code changed.
11. Commit in two commits: "Phase E exit check" (cards, README, phase doc) and "Phase E docs close-out" (ARCHITECTURE, roadmap, ml-plan, issues log).
12. Push `feat/phase-e-wrap-up`, open the PR, confirm CI is green, run /handoff.

## Files to create or change
- `docs/product/phase-e-decisions.md`: exit check section, carried list, Vale fixes.
- `ml/README.md`: data snapshot note, layout row, gaps found in step 4.
- `ml/model-cards/*.md`: only gaps found in step 2.
- `ARCHITECTURE.md`: `ml/` row, worker serving if missing.
- `docs/product/ml-plan.md`: dated status lines in Sequence.
- `docs/product/roadmap.md`: Phase E done marker.
- `docs/process/issues-log.md`: status changes only.
- No new files except the plan. Expected diff: about 150 to 250 lines.

## Tests (written first for chess logic)
- No chess logic changes, so no new tests.
- `uv run pytest ml/tests -q` must still pass: 320 passed.

## Done means (each check has a command and its expected result)
- Exit test 1: the table in `phase-e-decisions.md` shows pass for all four model cards. Every `--help` call in step 2 exits 0.
- Exit test 2: the worktree run finishes from the README alone. `theme_eval --limit 20000` prints an F1 table. The result and the snapshot difference are recorded.
- `git worktree list` shows only the main checkout.
- `grep -c "| open |" docs/process/issues-log.md` shows no Session E lines with open status. Check with `grep "Session E" docs/process/issues-log.md | grep -c "| open |"`, expected 0.
- `uvx pre-commit run --all-files` passes.
- `uv run pytest ml/tests -q`: 320 passed.
- CI green on the PR.

## Docs (what this change updates: docstrings, reference, how-to, ADR, README, glossary)
- The whole task is docs. No ADR: no new decision. ADR 0013 and 0014 stay as they are.
- Glossary: no new terms.

## Decisions for Shrish (plain language: options, recommendation, why)
1. How real is the exit test 2 rerun?
   - A (recommended): a fresh worktree that downloads the puzzle file (307 MB, about 5 minutes) and builds its own venv from the uv cache. This is what a new developer does, so it tests the README honestly. It needs about 1 GB of free disk for a short time and the same RAM as the October build.
   - B: a fresh worktree that copies the existing raw file into `ml/data/raw/`. No download and the same snapshot, so the numbers match exactly. It skips the download step, the one most likely to break for a new developer.
2. E7 has no `ml/experiments/coach-eval/README.md`, unlike E5 and E6. The `ml/README.md` layout says one folder per experiment.
   - A (recommended): leave it out. The "Coach eval" section in `ml/README.md` and the card already hold the commands. A third copy would drift.
   - B: add a short folder README that points to both. Change the layout row to match either way.

## Risks and things out of scope
- The download can stall on the slow SSD or the Lichess cap. The script keeps a `.part` file and resumes on rerun. If it fails twice, fall back to decision 1 B and record why.
- DuckDB build of 6 million rows: the October build took 60 seconds within the laptop limits. Check free RAM first and run nothing else alongside.
- Out of scope: reruns of any model, fixes to carried issues, the paid judge run, E3, the D-phase coach, any product code.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- None

## Review (Cowork, 2026-11-22)

Verdict: approved with changes. Checklist items 1 to 11 pass. Scope matches the roadmap's Phase E close. No dependencies. No Docker. Size fits about 250 lines. The October puzzle data is present in `ml/data/puzzles/`, so the step 4 comparison can run.

### Required changes
1. Exit test 2 is a dry run by Claude Code, not by a new developer. Record it that way in `phase-e-decisions.md`. List every step where you used knowledge from outside `ml/README.md`, such as a flag, a path or an error fix. Each of those counts as a README gap and gets fixed in step 5.
2. Docker Desktop is now installed on the laptop. Before step 4, confirm it is not running: `docker info` must fail. Check free RAM before the DuckDB build: `Get-CimInstance Win32_OperatingSystem | Select-Object FreePhysicalMemory` must show at least 3 GB (3000000 KB). If it shows less, stop and tell Shrish.
3. Before step 4, check free disk on the worktree drive: at least 3 GB. The worktree venv and the Parquet files need about 2 GB. Step 6 deletes the whole worktree, `.venv` included, and the done check confirms the folder is gone.
4. Step 7, Vale fixes: find issues 143 and 150 by their text, not by line numbers 61, 105 and 107. E7 added lines to `phase-e-decisions.md`, so those numbers may have moved.
5. Step 9: facts engine depth and reasoning claim types already exist as issues 173, 177 and 178. In the carried list, point those two follow-ups at the existing issue numbers. Only audit grouping is a new carried line. No duplicate entries.

### Decisions
1. Accepted A: a fresh download. It tests the step a new developer is most likely to break on. If the download fails twice, use B and record why, as the Risks section says.
2. Accepted A: no `ml/experiments/coach-eval/README.md`. Update the layout row in `ml/README.md` so it does not promise one folder per experiment.

### Change on 2026-11-22 (Cowork)
- Review change 2 relaxed. The SSD is replaced, so paging is safe. The 3 GB free-RAM bar is dropped.
- Kept: `docker info` must fail before step 4. DuckDB keeps its default memory cap.
- An out-of-memory stop in the build ends step 4. Record it in "Exit test 2".
