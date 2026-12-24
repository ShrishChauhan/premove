# Contributing

This page tells you how to make a change and get it merged. To set up your computer and run the project, follow `docs/tutorials/getting-started.md` first.

## Before you start

1. Read `ARCHITECTURE.md` for the code map and the invariants.
2. Read the part of `docs/` that your change touches. `docs/README.md` lists the sections.
3. Look up project terms in `docs/reference/glossary.md`. Use the same terms in code and docs.

## Workflow

1. Write a short plan for any change that is more than a small fix. Use `setup/plan-template.md`. Save it in `plans/`.
2. Get the plan reviewed before you write code.
3. Create a branch from `main` named `feat/<task>`, for example `feat/move-tags`.
4. Write tests first for chess logic. Then write the code.
5. Update the docs that your change affects (see "Documentation" below).
6. Run the checks in "Checks before you push".
7. Push the branch and open a pull request against `main`.
8. Wait for green CI and a review. The repository owner merges with "Squash and merge".

Keep each pull request near 400 changed lines, not counting generated files and lockfiles. Split larger work into more pull requests.

## Checks before you push

Run these from the repo root:

| Area | Command |
|---|---|
| All hooks (gitleaks, ruff, ESLint, Vale, file checks) | `uvx pre-commit run --all-files` |
| Python tests | `uv run pytest -q --tb=short` |
| Python types | `uv run mypy` |
| Web lint, format, types | `npm run lint -w @premove/web`, `npm run format:check -w @premove/web`, `npm run typecheck -w @premove/web` |
| Web tests | `npm test -w @premove/web` |
| Package lint | `npm run lint -w @premove/chess-core -w @premove/api-client` |
| Package format, types, tests | `npm run format:check -w @premove/chess-core`, `npm run typecheck -w @premove/chess-core`, `npm test -w @premove/chess-core` |
| End-to-end | `npm run build -w @premove/web`, then `npm run e2e -w @premove/web` |

If you change an API route or model, regenerate the client and commit the result:

```
uv run python -m premove.openapi_export packages/api-client/openapi.json
npm run generate -w @premove/api-client
```

## Commits and pull requests

- Write the commit subject in the imperative, 72 characters or fewer. Example: `Add clock buckets to move tags`.
- Put the reason in the body when it is not obvious from the diff.
- The pull request description states what changed, why, and how you tested it.
- Do not push to `main`. Do not force-push a shared branch. Do not skip hooks with `--no-verify`.

## Dependencies

- Add a library, service or top-level folder only when the plan lists it with a reason and its license.
- Prefer permissive licenses (MIT, BSD, Apache-2.0). Do not copy GPL or AGPL code into the repo.
- Dependabot opens grouped update pull requests each month.
- Every pull request, Dependabot's included, gets a review by a second account before merge. Green CI alone is not enough.
- Pinned versions are listed in `docs/reference/versions.md`.

## Secrets and configuration

- Put each new variable in `.env.example` with a safe local placeholder, in the same commit that uses it.
- Never commit `.env`. Never put a real secret in code, tests or docs.

## Documentation

A change is not done until its docs are done. Follow `docs/reference/documentation-style.md`.

| If your change adds or changes | Update |
|---|---|
| A public function, class or component | Its docstring or TSDoc comment |
| An API route | Route summary, description and response models |
| An environment variable | `.env.example` and `docs/reference/environment.md` |
| A command or workflow | The matching page in `docs/how-to/` |
| A lasting technical choice | A new decision record in `docs/explanation/decisions/` |
| A project term | `docs/reference/glossary.md` |

## Report a problem

Open a GitHub issue. State what you did, what you expected and what happened. Add the command output.
