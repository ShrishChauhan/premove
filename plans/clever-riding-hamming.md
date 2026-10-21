# Plan: Session C1, docs lint

- Status: in progress
- Session: C1
- Task: Turn on docstring, TSDoc and prose linting. Document all existing code. Add folder READMEs and a Docs step.
- Branch: feat/docs-lint
- Date: 2026-10-21

## Context
- C0 (PR #16) is merged as `0e15154`. The docs now sit in Diátaxis folders.
- C1 row in `docs/product/phase-c-decisions.md`: ruff `D` rules, `eslint-plugin-jsdoc` on exports, Vale project style, all in pre-commit and CI. Docstrings and TSDoc for all existing code. Folder READMEs. Docs step in the plan template and review checklist.
- C1 done means: lint passes with the new rules on. Vale runs in CI as warnings.
- Why now: C2 to C9 write new code. The checks must exist before that code, so it follows the standard from its first line.
- Rules for the content come from `docs/reference/documentation-style.md` (sections 5, 7, 8).

Measured on main (read-only `ruff check --select D`, Google convention): 156 findings.
- 110 are `D103` in test files. 22 `D100`, 17 `D101`, 4 `D104`, 3 `D415`.
- Without tests: about 55 findings in `api/src`, `api/migrations`, `workers/src` and `tools/`.
- TypeScript: 6 hand-written exports need TSDoc (`createApiClient`, `getApiHealth`, `ApiHealth`, `RootLayout`, `metadata`, two pages).

## Goal
- `uvx pre-commit run --all-files` passes with ruff `D` (Google convention) on.
- `npm run lint -w @premove/web` passes with `eslint-plugin-jsdoc` on exported items.
- Vale runs on Markdown in pre-commit and in the CI `lint` job. It reports warnings and never fails.
- `api/`, `web/`, `workers/` and `packages/api-client/` each have a README with the 5 headings from style section 7.
- `setup/plan-template.md` and `docs/process/review-checklist.md` have a Docs step.

## Steps (in order, with file paths)
1. Create `feat/docs-lint` from main.
2. Ruff `D` rules. In root `pyproject.toml` add:
   - `[tool.ruff.lint] extend-select = ["D"]`
   - `[tool.ruff.lint.pydocstyle] convention = "google"`
   - `[tool.ruff.lint.per-file-ignores]`: `"*/tests/*" = ["D"]` (test names state the behavior, style section 5). `"api/migrations/versions/*" = ["D103"]` (Alembic `upgrade` and `downgrade` need no docstring).
   - Commit: "Turn on ruff docstring rules" (config only, so the next commit shows only docstrings). This commit also carries the uncommitted `docs/process/issues-log.md` edit (Cowork scaling review lines). (Review change 3)
3. Python docstrings. Run `uvx ruff@0.17.1 check --select D` and fix each finding by hand. Google style. One line where the name says enough. `Args:` and `Returns:` only where a parameter needs a reason.
   - Files: `api/src/premove/{__init__,main,settings,openapi_export}.py`, `auth/dependencies.py`, `db/{__init__,engine,models}.py`, `health/router.py`, `jobs/{__init__,names,router}.py`, `api/migrations/env.py`, the 3 revision files (`D415` only), `workers/src/premove_workers/{__init__,tasks,worker}.py`, `tools/excalidraw_convert.py`.
   - Turn a `#` comment above a public function into its docstring. Keep `#` comments that explain a reason inside a function.
   - Do not change code. Only docstrings and comments.
   - Check: `uv run mypy`, `uv run pytest -q --tb=short`, `uv run python -m premove.openapi_export packages/api-client/openapi.json` then `git diff --exit-code packages/api-client`. Route docstrings can change the OpenAPI `description`. If so, regenerate both client files and commit them with the docstrings.
   - Commit: "Add docstrings to Python code".
4. TSDoc with `eslint-plugin-jsdoc`.
   - `npm install --save-dev eslint-plugin-jsdoc@65.4.0 -w @premove/web`.
   - `web/eslint.config.mjs`: add one config block after `nextTs` and before `prettier`. Rules: `jsdoc/require-jsdoc` with `publicOnly: true` and contexts for exported functions, arrow functions, type aliases and interfaces. Plus `jsdoc/require-param`, `jsdoc/check-param-names`, `jsdoc/no-types` (types come from TypeScript). No other jsdoc rules.
   - Write TSDoc on `web/app/layout.tsx`, `web/app/page.tsx`, `web/app/status/page.tsx`, `web/app/status/health.ts`. Turn the existing `//` comments above exports into TSDoc.
   - Write TSDoc on `packages/api-client/src/index.ts` by hand (see Decision 1).
   - Check: `npm run lint -w @premove/web`, `npm run format:check -w @premove/web`, `npm run typecheck -w @premove/web`, `npm test -w @premove/web`.
   - Commit: "Check TSDoc on web exports".
5. ESLint in pre-commit. Add a `repo: local` hook `eslint-web` to `.pre-commit-config.yaml`: `language: system`, `entry: npm run lint -w @premove/web --silent`, `files: ^web/.*\.(ts|tsx|mjs)$`, `pass_filenames: false`.
   - `.github/workflows/ci.yml` lint job: `SKIP=gitleaks-system,eslint-web`. The `web` job already runs `npm run lint`, and the lint job has no `node_modules`. Update the comment there.
6. Vale.
   - Create `.vale.ini` at the root: `StylesPath = .vale/styles`, `MinAlertLevel = suggestion`, `[*.md] BasedOnStyles = Premove`. No Vale packages, so no `vale sync`.
   - Create `.vale/styles/Premove/` with one YAML file per rule, all `level: warning`:
     - `SentenceLength.yml`: more than 25 words in a sentence (STE 6.3).
     - `Banned.yml`: seamless, robust, powerful, blazing, effortless, leverage.
     - `PhrasalVerbs.yml`: a short substitution list, for example "take out" to "remove", "fire up" to "start", "find out" to "learn", "carry out" to "do".
     - `EmDash.yml` and `Semicolons.yml`: flag both in prose. Vale skips code blocks and code spans in Markdown.
     - `Contractions.yml`: "don't", "can't", "isn't" and similar (STE 4.2).
     - `Terms.yml`: glossary synonyms, for example "lesson" or "drill" to "training session" (glossary in `docs/reference/glossary.md`).
   - Add a `repo: local` hook `vale` to `.pre-commit-config.yaml`: `language: python`, `additional_dependencies: ["vale==3.22.0.0"]`, `entry: vale`, `types: [markdown]`, `exclude: ^(plans|diagrams)/`, `verbose: true` (so warnings show when the hook passes).
   - Vale exits 0 when it finds only warnings. So the hook and CI report and never fail. C9 switches the levels to `error`.
   - Run `uvx pre-commit run vale --all-files`. Record the warning count in HANDOFF.md. Fix no prose in this session. C9 owns that.
   - Commit: "Add Vale with the Premove style".
6b. Dependabot ignore rules and review rule (Review changes 1, 2, 4). One commit: "Dependabot ignore rules and review rule".
   - `.github/dependabot.yml`: npm entry ignores `version-update:semver-major` for `typescript`, `@types/node` and `eslint`. Docker entry ignores `version-update:semver-major` and `version-update:semver-minor` for `python` and `node`. Patch updates still arrive.
   - `CONTRIBUTING.md` "Dependencies": "Every pull request, Dependabot's included, gets a Cowork review before merge. Green CI alone is not enough."
   - `docs/process/review-checklist.md` diff review: "A Dependabot PR keeps the pinned versions: TypeScript 5.x, Node 24, Python 3.13, ESLint 9."
   - Pinned versions: new `docs/reference/versions.md` (chosen over `environment.md`, which lists only environment variables). Link it from `docs/README.md`.
   - Stay on ESLint 9. HANDOFF.md lists the command for Shrish to close #14.
   - `docs/process/issues-log.md`: set the C0 `tools/web-only/` item to answered: "Example paths stay in code spans. A lasting link check is decided in C9 (handover)."
7. Folder READMEs, with the 5 headings from style section 7 (What it is, Entry points, How to run it, How to test it, Where to read more).
   - Create `api/README.md`, `web/README.md`, `packages/api-client/README.md`.
   - Rewrite `workers/README.md` to the same headings. Keep its run command.
   - Commands come from `CONTRIBUTING.md` and `docs/tutorials/getting-started.md`. Link to them instead of copying long sections.
   - Commit: "Add folder READMEs".
8. Docs step (style section 8 and phase-c-decisions "Documentation is part of done").
   - `setup/plan-template.md`: new heading `## Docs (what this change updates: docstrings, reference, how-to, ADR, README, glossary)` after "Done means".
   - `docs/process/review-checklist.md`: plan review item 11 "Docs: the plan has a Docs step that names each doc it updates, or says none." Diff review item 8 "Docs: the diff updates each doc the Docs step names."
   - `CONTRIBUTING.md` line 30: list Vale and ESLint in the hooks row.
   - Commit: "Add a Docs step to plans and reviews".
9. Run every check (see "Done means").
10. Push `feat/docs-lint`, open the PR, confirm CI is green (`gh run watch`), run /handoff. /handoff comes before merge review.

## Files to create or change
- Change: `pyproject.toml`, `.pre-commit-config.yaml`, `.github/workflows/ci.yml` (one SKIP line and its comment)
- Change (docstrings only): 19 Python files listed in step 3
- Maybe change: `packages/api-client/openapi.json`, `packages/api-client/src/schema.d.ts` (regenerated only if route docstrings change the OpenAPI text)
- Change: `web/package.json`, `package-lock.json`, `web/eslint.config.mjs`
- Change (TSDoc only): `web/app/layout.tsx`, `web/app/page.tsx`, `web/app/status/page.tsx`, `web/app/status/health.ts`, `packages/api-client/src/index.ts`
- Create: `.vale.ini`, `.vale/styles/Premove/` (7 YAML files)
- Create: `api/README.md`, `web/README.md`, `packages/api-client/README.md`. Rewrite: `workers/README.md`
- Change: `setup/plan-template.md`, `docs/process/review-checklist.md`, `CONTRIBUTING.md`
- Step 6b: `.github/dependabot.yml`, new `docs/reference/versions.md`, `docs/README.md` (index link), `docs/process/issues-log.md`
- End of session: `HANDOFF.md`, `docs/process/session-log.md`, this plan's Status

Size estimate: docstrings about 150 lines, TSDoc about 40, lint config about 40, Vale about 90, READMEs about 100, Docs step about 10. Total about 430, lockfile excluded. See Decision 2.

## Tests (written first for chess logic)
- No chess logic and no behavior change, so no new tests.
- Existing suites must stay green: `uv run pytest -q --tb=short`, `npm test -w @premove/web`, `npm run e2e -w @premove/web` runs in CI.
- The lint rules are the test. Before step 3, confirm the rules fail on main (156 findings measured above). After step 3, they pass.
- Vale proof: add a scratch Markdown file with "robust" and an em dash, run the hook, see 2 warnings and exit 0. Delete the file. Do not commit it.

## Done means (each check has a command and its expected result)
- `uvx pre-commit run --all-files` exits 0. The `vale` hook prints warnings and passes.
- `uvx ruff@0.17.1 check` (root config, D on) prints "All checks passed!".
- `npm run lint -w @premove/web` exits 0 with jsdoc rules on. Remove one TSDoc comment locally and it fails (manual check, not committed).
- `uv run mypy` and `uv run pytest -q --tb=short` pass.
- `npm run format:check -w @premove/web`, `npm run typecheck -w @premove/web` and `npm test -w @premove/web` pass.
- OpenAPI drift check (step 3) shows no diff.
- CI on the PR: `changes`, `lint`, `secrets`, `python`, `web`, `e2e`, `docker` green. The `lint` log shows Vale warnings.
- `Get-ChildItem api,web,workers,packages/api-client -Filter README.md` lists 4 files.

## Docs (what this change updates)
- This session adds the Docs step, and follows it now.
- `CONTRIBUTING.md`: hooks row names Vale and ESLint.
- `docs/reference/documentation-style.md` section 8 already describes these checks. No change, unless the final rule list differs. Then update section 8.
- 4 folder READMEs. No new glossary term. No new decision record (Vale and docstring rules are already decided in phase-c-decisions).

## Decisions for Shrish (plain language: options, recommendation, why)
Accepted on 2026-10-21: 1A, 2A, 3 as recommended.
1. TSDoc check for `packages/api-client`. ESLint runs only inside `web/`, so it cannot see `packages/`.
   - A: Write the TSDoc by hand now. C3 sets up lint for `packages/` when it creates `packages/chess-core`. **Recommended.** One file, no new config now.
   - B: Add an ESLint config and `lint` script to `packages/api-client` now. Needs `typescript-eslint` as a direct dependency there. More setup for one file.
2. Size. The estimate is about 430 lines, just over the 400 line guide.
   - A: Keep one session. Folder READMEs go last. If the diff passes 450 lines before step 7, stop and move READMEs to a C1b session. **Recommended.** The checks and docstrings belong together, and most lines are short docstrings.
   - B: Split now. C1a: ruff, ESLint, docstrings, TSDoc. C1b: Vale, READMEs, Docs step.
3. Ruff `D` in tests. Recommended: ignore `D` in `*/tests/*`. The style guide says test names state the behavior. The other option adds about 110 one-line docstrings that repeat the test names.

## Risks and things out of scope
- Out of scope: fixing Vale warnings in existing prose (C9). Route `summary` and `description` fields on FastAPI routes (style section 5 asks for them. Phase D adds real routes. Only docstrings here). ESLint for `packages/` (Decision 1).
- Risk: the PyPI `vale` package downloads the Vale binary on first run. CI needs network for it. The pre-commit cache in the lint job keeps it after the first run.
- Risk: ruff `D` and ruff-format can disagree on blank lines after docstrings. Run `ruff format` after the fixes.
- Risk: the `eslint-web` hook needs `node_modules`. A fresh clone must run `npm ci` before committing web files. `docs/tutorials/getting-started.md` already says to run `npm ci`.
- Risk: route docstrings may change `openapi.json`. Step 3 checks and regenerates.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- `eslint-plugin-jsdoc` 65.4.0, npm dev dependency of `@premove/web`. BSD-3-Clause. Reason: checks TSDoc on exports. ESLint and `eslint-config-next` have no doc comment rules. Named in phase-c-decisions.
- `vale` 3.22.0.0 from PyPI, only inside the pre-commit hook env (not in `pyproject.toml` or `uv.lock`). MIT. Reason: prose lint for the STE-lite rules. ruff and ESLint do not check Markdown. Named in phase-c-decisions.
- New top-level folder `.vale/` and file `.vale.ini`. Reason: Vale reads its config and styles from these paths. Named in phase-c-decisions.
- ruff `D` rules: no new tool. Ruff is already pinned at 0.17.1.

## Review (Cowork, 2026-10-21)
Verdict: approve with changes.

Checked: the per-commit split (config, then docstrings) keeps the diff readable. Ignoring `D` in tests and `D103` in migrations matches style section 5. `eslint-plugin-jsdoc` 65.4.0 declares ESLint 9 and 10 support. The Vale hook through PyPI adds no project dependency. Warnings-only Vale matches the decision.

Required changes:
1. The plan leaves out three items from the /pickup prompt. Add them as one step and one commit, "Dependabot ignore rules and review rule":
   - `.github/dependabot.yml`: ignore `version-update:semver-major` for `typescript`, `@types/node` and `eslint` (npm entry). Ignore `version-update:semver-major` and `version-update:semver-minor` for the `python` and `node` images (docker entry). Patch updates still arrive.
   - `CONTRIBUTING.md` "Dependencies": "Every pull request, Dependabot's included, gets a Cowork review before merge. Green CI alone is not enough." `docs/process/review-checklist.md` diff review: "A Dependabot PR keeps the pinned versions: TypeScript 5.x, Node 24, Python 3.13, ESLint 9."
   - Pinned versions in one place: add a short "Pinned versions" list to `docs/reference/environment.md` or a new `docs/reference/versions.md` (your choice, say which).
2. ESLint #14: stay on ESLint 9. `eslint-config-next` 16.4.2 depends on `eslint-plugin-react`, `eslint-plugin-import` and `eslint-plugin-jsx-a11y`, and none of them declares ESLint 10 in its peer dependencies. After the PR, Shrish closes #14: `gh pr close 14 --comment "Stay on ESLint 9 until eslint-config-next plugins support 10. Ignore rule added."`. Put this command in HANDOFF.md.
3. Commit the uncommitted `docs/process/issues-log.md` edit (Cowork scaling review lines) in the first commit.
4. Issues log: answer the C0 item about the example path `tools/web-only/`. Note: "Example paths stay in code spans. A lasting link check is decided in C9 (handover)." Set it to answered.
5. Size: Decision 2 A stands, and the split point is still before step 7 (folder READMEs). The Dependabot step goes before the READMEs.

Decisions: accept all 3 as recommended.

Notes:
- Vale `Terms.yml`: keep the list short (3 to 5 pairs from the glossary). A long list makes noise before C9.
- If the Vale binary download fails in CI, log it and keep the hook local only. Do not block the session on it.
