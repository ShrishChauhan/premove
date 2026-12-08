# Plan: H2a, dump v2 for a second month

- Status: done
- Session: H2a (Phase H). First step of H2 (transfer noise), pulled forward to launch the long Kaggle job.
- Task: let `kaggle_run` push, watch and fetch the dump job for any month, then launch 2026-11.
- Branch: `feat/dump-month`
- Date: 2026-12-07

## Goal
- H2 needs weekly miss rates per theme over 8 weeks. October alone gives 4.4 weeks. November adds 4.3.
- The October kernel (version 5) is running. A push to the same kernel would replace it, so each extra month gets its own kernel.

## Steps (in order, with file paths)
1. Tests first in `ml/tests/test_kaggle_run.py`:
   - `--month 2026-11` with `--job dump` pushes kernel `premove-dump-extract-2026-11` with `--month 2026-11` in `job.json`.
   - No `--month` keeps kernel `premove-dump-extract` and month 2026-10, so the running kernel's fetch works.
   - `status` and `fetch` use the same kernel for the same month.
   - `--month` with `--job theme` is refused.
2. `ml/src/premove_ml/kaggle_run.py`: `--month` flag. `_dump_spec(month)` returns the dump `Job` with that kernel and month (`dataclasses.replace`). `kernel_metadata` takes the spec.
3. Checks, diff review, PR, merge with tools/merge-pr.ps1.
4. Launch: `kaggle_run push --job dump --month 2026-11 --user shrishchauhan`. Then `status`.

## Files to create or change
- `ml/src/premove_ml/kaggle_run.py`, `ml/tests/test_kaggle_run.py`, `ml/model-cards/dump-positions.md` (Reproduce line for another month), HANDOFF.md, session log.

## Tests (written first for chess logic)
- No chess logic. Runner tests listed in step 1. Every test fakes the shell, so none touches Kaggle.

## Done means (each check has a command and its expected result)
- `uv run --package premove-ml pytest ml/tests -q -p no:cacheprovider`: all pass. ruff and mypy clean.
- `kaggle_run status --job dump --month 2026-11 --user shrishchauhan` prints RUNNING.

## Docs
- Dump card Reproduce section. Module docstring of `kaggle_run`.

## Decisions for Shrish
- None. The month and the per-month kernel follow from H2's 8-week need and the running October kernel.

## Risks and things out of scope
- Two Kaggle CPU sessions at once. Kaggle allows several. Each streams its own month from Lichess.
- Out of scope: the H2 analysis itself.

## New dependencies, services or top-level folders
- None. One new Kaggle kernel under Shrish's account, like the existing ones.

## Review (self-review, replaces the Cowork review per Shrish on 2026-12-07)
- Verdict: approve
- Required changes: none.
- Notes: checklist 1 to 11 pass. Small change. The running October kernel stays untouched.
