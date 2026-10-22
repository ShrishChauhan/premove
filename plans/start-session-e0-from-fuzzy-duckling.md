# Plan: Session E0, ML workspace and puzzle data

- Status: done (review changes 1 to 7 applied, PR #32)
- Session: E0 (docs/product/phase-e-decisions.md, session plan table)
- Task: `ml/` uv workspace member, gitignored data, MLflow, model card template, `ml/README.md`, puzzle DB build script, frozen split, CI `ml` path rule
- Branch: feat/ml-setup
- Date: 2026-10-22

## Context
- Phase C stopped at C7a. PRs #30 and #31 are merged. C6b (design) is paused.
- Phase E starts now because E1 builds the puzzle table that D4 needs.
- E0 builds the base that every later ML session uses. It has data, a fixed split, run logs and a card template. It trains no model.
- Four Phase D and E docs are uncommitted on main. They go into the first commit on the branch.

## Goal
- `uv run --package premove-ml python -m premove_ml.puzzles` downloads the Lichess puzzle DB, checks it and writes Parquet with a frozen split column.
- The script fails if a row is lost or a check fails. It logs the row count and split sizes to MLflow.
- CI lints, type checks and tests `ml/` on small synthetic fixtures. It never downloads data.

## Steps (in order, with file paths)
1. `git switch -c feat/ml-setup` from main. The uncommitted doc changes come along.
2. Commit 1 (docs only): `docs/product/phase-d-decisions.md`, `docs/product/phase-e-decisions.md`, `docs/product/roadmap.md`, `docs/product/design-notes.md`. Message: "Docs: Phase D and Phase E session plans".
3. Create `ml/pyproject.toml`: package `premove-ml`, module `premove_ml`, `uv_build` backend (same as `workers/pyproject.toml`). Dependencies: `duckdb`, `mlflow`. Nothing else yet.
4. Root `pyproject.toml`: add `"ml"` to workspace members and `premove-ml = { workspace = true }` to sources. Add `"ml/src"` to ruff `src`. Leave root mypy `files` and pytest `testpaths` unchanged, so the python job needs no ML libraries.
5. Run `uv lock`. Check that `uv sync --locked` (python job) does not install duckdb or mlflow.
6. Add `COPY ml/pyproject.toml ml/pyproject.toml` to `api/Dockerfile` and `workers/Dockerfile`. uv checks the lock against every member, so the images need the file. The images still install only their own package.
7. Tests first: `ml/tests/test_split.py` and `ml/tests/test_puzzles.py` (see Tests). Run them and see them fail.
8. `ml/src/premove_ml/split.py`: `split_of(puzzle_id) -> "train" | "validation" | "test"`. Rule: the first 8 hex digits of md5(id) as an integer, mod 100. Below 80 is train, below 90 validation, else test. `SPLIT_SQL` holds the same rule as a pure DuckDB SQL expression with an explaining comment. No Python UDF (review 5). md5 is stable across versions. DuckDB `hash()` is not.
9. `ml/src/premove_ml/paths.py`: `ML_ROOT`, `DATA_DIR = ml/data`, `MLRUNS_DIR = ml/mlruns`, resolved from the package location, not the working directory.
10. `ml/src/premove_ml/puzzles.py` with a `main()` CLI:
    - `download(url, dest)`: `urllib.request` streams `https://database.lichess.org/lichess_db_puzzle.csv.zst` in chunks to `ml/data/raw/<name>.part`, then renames it on success (review 2, 3). Browser user agent and a timeout. A failed or short download exits non-zero and deletes no existing file. It skips the download if the file exists, unless `--refresh` is passed. It records the sha256, size in bytes, the `Last-Modified` header when present, and the download date (review 4).
    - `build(src_zst, out_parquet)`: DuckDB with `memory_limit = '2GB'` and `threads = 2` (review 6) reads the `.csv.zst` directly. No CSV file is ever written. Columns are fixed by name and type. `strict_mode` and no `ignore_errors`, so a bad row stops the build. It adds `split` from `SPLIT_SQL` and writes `ml/data/puzzles/puzzles.parquet` with zstd compression.
    - `check(...)`: header has the 10 expected columns in order. Parquet row count equals the CSV row count. PuzzleId has no nulls and no duplicates. FEN and Moves are not empty. Optional `--expected-rows N` compares with the count on database.lichess.org.
    - Writes `ml/data/puzzles/manifest.json`: source URL, sha256, size in bytes, Last-Modified, download date, row count, split sizes, split rule version `v1`.
    - Logs one MLflow run (experiment `data-puzzles`): parameters (source sha256, rule version, git commit), metrics (rows, train, validation, test).
    - Prints only counts and the schema. It never prints rows (project rule).
11. `ml/src/premove_ml/tracking.py`: `start_run(experiment)` sets the tracking URI to `sqlite:///<ML_ROOT>/mlruns/mlflow.db` (built from `paths.py`), artifacts in `ml/mlruns/artifacts/` (review 1), and tags the git commit. One helper, so later sessions log the same way.
12. `.gitignore`: add `ml/mlruns/`. `data/` already covers `ml/data/`.
13. `ml/model-cards/TEMPLATE.md`: data (with data version), baseline, metric, test split result, reproduce command, limits.
14. `ml/README.md`: setup (`uv sync --package premove-ml`), rebuild the puzzle data, where data and runs live, split rule, how to open the MLflow UI, layout. `experiments/` and `notebooks/` get created by the first session that needs them (E1, E3).
15. CI: in `.github/scripts/ci-changes.sh`, add `ml=$(matches '^(ml/|pyproject\.toml$|uv\.lock$|\.python-version$)')`, an `ml=` output line and `all` handling. `ml/pyproject.toml` changes also set `docker=true`, because both images copy it. In `.github/workflows/ci.yml`, add an `ml` output to `changes` and an `ml` job with the uv cache enabled (review 7): `uv sync --locked --all-packages`, `uv run mypy ml/src ml/tests`, `uv run pytest ml/tests -q --tb=short`. Ruff already runs on all files in the lint job.
16. Run the real build once on the laptop. Record the time, the row count and the split sizes in the PR body. Do not print rows.
17. Docs step (see Docs). Run `uvx pre-commit run --all-files`.
18. Push `feat/ml-setup`, open the PR, confirm CI is green, run /handoff.

## Files to create or change
- Create: `ml/pyproject.toml`, `ml/README.md`, `ml/model-cards/TEMPLATE.md`, `ml/src/premove_ml/{__init__,paths,split,tracking,puzzles}.py`, `ml/tests/{test_split,test_puzzles}.py`, `docs/explanation/decisions/0013-ml-workspace-member.md`.
- Change: `pyproject.toml`, `uv.lock`, `.gitignore`, `api/Dockerfile`, `workers/Dockerfile`, `.github/scripts/ci-changes.sh`, `.github/workflows/ci.yml`, `ARCHITECTURE.md`, `README.md` (CI section), `docs/how-to/add-a-ci-path-rule.md`, `docs/reference/versions.md`, `docs/reference/glossary.md`, `docs/product/phase-e-decisions.md` (E0 done note).
- Commit 1 only: the four uncommitted docs above.

## Tests (written first)
- `test_split.py`
  - `split_of` returns the same split for the same id across calls.
  - On 10,000 synthetic ids, shares land within 1 point of 80/10/10.
  - `SPLIT_SQL` in DuckDB gives the same split as `split_of` for 1,000 synthetic ids.
  - Known ids pin to known splits. This catches a later change to the rule.
- `test_puzzles.py` (fixtures built in `tmp_path`: tests write a 30-row synthetic CSV, then DuckDB writes it as `.csv.zst`. No fixture file enters git, since `.gitignore` blocks `*.zst`.)
  - `build` writes Parquet with the 10 columns plus `split`, and the row count matches.
  - A wrong header fails with a clear error.
  - A duplicate PuzzleId fails `check`.
  - A malformed row (wrong column count) stops the build.
  - `--expected-rows` mismatch fails.
  - `main` with a local file and a temp MLflow dir writes `manifest.json` and logs one run with the split metrics.
  - `download` is not tested over the network. A test uses a local `file://` URL for the stream-to-file path.

## Done means (each check has a command and its expected result)
- `uv run --package premove-ml python -m premove_ml.puzzles` exits 0. It prints a row count equal to the CSV row count and the three split sizes.
- `uv run --package premove-ml python -m premove_ml.puzzles --expected-rows <count from database.lichess.org>` exits 0.
- `uv run pytest ml/tests -q --tb=short`: all pass.
- `uv run mypy ml/src ml/tests`: no errors. `uv run mypy` and `uv run pytest -q` (api, workers) still pass.
- `printf 'ml/x.py\n' | bash .github/scripts/ci-changes.sh` prints `ml=true`, `python=false`, `web=false`, `docker=false`. `printf 'ml/pyproject.toml\n'` also prints `docker=true`.
- `git status --ignored` lists `ml/data/` and `ml/mlruns/` as ignored. `git ls-files ml` shows no data.
- `docker build -f api/Dockerfile .` still builds (CI docker job).
- CI green on the PR.

## Docs (what this change updates)
- Docstrings (Google style, ruff D) on every public function.
- ADR 0013: `ml/` as a uv workspace member, data never in git, split rule v1, MLflow local store.
- `ml/README.md`: the one-file guide for exit test 2.
- `ARCHITECTURE.md` code map row for `ml/`. `README.md` CI section names the `ml` job. `add-a-ci-path-rule.md` "Rules that already apply" gains the ml rule.
- `docs/reference/versions.md`: duckdb and mlflow versions. Glossary: "frozen split", "model card", "data version".

## Decisions for Shrish (plain language: options, recommendation, why)
1. Phase E decision 1 (folder): `ml/` as a uv workspace member with gitignored data. Recommended, and this plan assumes it. Decisions 2 to 4 belong to later sessions.
2. Libraries for E0: only duckdb and mlflow. Polars, LightGBM, scikit-learn and ONNX get added in the session that first uses them (guardrail: no code for later needs). Recommended. The other option is to add them all now as the phase doc lists.
3. Keep the downloaded `.zst` (about 250 MB) in `ml/data/raw/`: A) keep it, so a rebuild skips the download and the sha256 stays checkable (recommended). B) delete it after the Parquet is written to save disk.
4. Row count check against the source: Lichess publishes the count only on its web page. A) the script compares CSV rows with Parquet rows always, and with the web page count only when `--expected-rows` is passed (recommended). B) the script scrapes the page. That is fragile.

## Risks and things out of scope
- MLflow pulls in many packages (Flask, SQLAlchemy, pandas). Only the `ml` job and the laptop install them. Recent MLflow versions may deprecate the plain file store. If so, use a SQLite file inside `ml/mlruns/`. Same folder, still gitignored.
- The uv lock grows. The API and worker images do not change, because they install only their own package. The docker job checks this.
- The laptop has 2 cores and about 8 GB RAM. DuckDB streams the file. Set `memory_limit` to 2 GB in the build.
- The Lichess file updates over time. New puzzles fall into splits by the same hash. Old puzzles never move. The manifest records which file version each later number used.
- Out of scope: theme tagging, any model, game dumps, notebooks, experiments folder, Kaggle.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- Top-level folder `ml/`: approved in phase-e-decisions.md. Keeps heavy ML libraries out of the API and worker images.
- `duckdb` (MIT): reads the zstd CSV as a stream and writes Parquet in low memory. Python 3.13 has no zstd in the standard library, and pandas would load the whole file.
- `mlflow` (Apache-2.0): run tracking named in ml-plan.md and phase-e-decisions.md. Local folder only, no server.
- No new service.

## Review (Cowork, 2026-10-22)

Verdict: approved with changes. The plan is scoped well: one script, a frozen split, no model, no data in git. `.gitignore` already ignores `data/`, `*.parquet` and `*.zst` (checked). The Dockerfile step is correct: uv needs every member's `pyproject.toml` to check the lock.

### Required changes
1. MLflow backend: use SQLite from the start, `sqlite:///<ML_ROOT>/mlruns/mlflow.db`, with artifacts in `ml/mlruns/artifacts/`. MLflow 3 deprecates the plain file store, so do not build on it and switch later. `tracking.py` builds the URI from `paths.py`, so it works on Windows and Linux. The README shows the matching `mlflow ui --backend-store-uri` command.
2. Download safety: stream to `<name>.part`, then rename on success. An interrupted download must never look like a complete file. On a failed or short download, delete nothing the user has, and exit non-zero.
3. Download client: use the standard library `urllib.request`. It supports the `file://` test, needs no new dependency and streams in chunks. Set the browser user agent and a timeout.
4. Manifest: also record the file size in bytes and the server's `Last-Modified` header when present. These identify the Lichess file version without a published checksum.
5. `SPLIT_SQL`: write the exact DuckDB expression in the code with a comment that explains it. If DuckDB cannot cast the hex prefix to an integer directly, use another pure SQL form. No Python UDF and no Python loop over 6 million rows. The parity test is the judge.
6. DuckDB settings in `build`: `memory_limit = '2GB'` and `threads = 2`, to match the laptop. Record the build time in the PR body.
7. CI `ml` job: enable the uv cache like the python job, so MLflow does not download on every run.

### Decisions (all accepted as recommended)
1. `ml/` as a uv workspace member with gitignored data.
2. Only duckdb and mlflow in E0. Later libraries come with the session that uses them.
3. Keep the downloaded `.zst` in `ml/data/raw/`.
4. Always compare CSV rows with Parquet rows. Compare with the web page count only when `--expected-rows` is passed.

### Notes, no action
- A `uv.lock` change now triggers the `ml` job too, including Dependabot bumps. That is the right trade: a lock change can break the ML install.
- Phase E decisions 2 to 4 (python-chess, coach evaluation cost, E3) stay open. Ask Shrish in E1, E3 and E7.
