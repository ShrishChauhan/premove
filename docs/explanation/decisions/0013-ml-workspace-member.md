---
status: accepted
date: 2026-10-22
decision-makers: Shrish
---

# Keep ML work in an `ml/` uv workspace member, with data outside git

## Context and problem statement

Phase E trains and compares models on Lichess data. The libraries are large and the data files are hundreds of MB to tens of GB. The API and worker images must stay small. Every result must use the same frozen test split, so later sessions can compare numbers.

## Considered options

1. An `ml/` uv workspace member with gitignored data
2. A separate repository for ML work
3. ML code inside `workers/`

## Decision outcome

Chosen option: "an `ml/` uv workspace member", because it shares the lock, ruff and CI with the rest of the repo, and the images install only their own package.

- Data stays in `ml/data/`. Scripts download and rebuild it. No data file enters git.
- DuckDB reads the zstd CSV directly and writes Parquet, so no CSV file is written.
- Split rule v1: the first 8 hex digits of md5(id), mod 100. Under 80 is train, under 90 validation, the rest test. md5 gives the same split in Python and SQL in every version.
- MLflow logs to a SQLite file in `ml/mlruns/`. MLflow 3 deprecates the plain file store.

### Consequences

- Good: one `uv run` command rebuilds the data. A model card can name the exact data version and split.
- Good: the API and worker images do not change. Both Dockerfiles copy `ml/pyproject.toml` only for the uv lock check.
- Bad: `uv sync` at the root installs the ML libraries too, also in the CI python job. The uv cache keeps that fast.
- Bad: `uv.lock` grows, and a lock change runs the `ml` CI job.

## More information

- Plan: `plans/start-session-e0-from-fuzzy-duckling.md`
- Session plan: `docs/product/phase-e-decisions.md`
- How to rebuild: `ml/README.md`
