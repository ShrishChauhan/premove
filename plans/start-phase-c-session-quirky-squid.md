# Session C0: docs structure

- Status: in progress
- Session: C0 (Phase C)
- Task: Move docs into the Diátaxis folders, commit the Cowork drafts, move README run steps into a tutorial, fix every path
- Branch: feat/docs-structure
- Date: 2026-10-21

## Context (from HANDOFF.md)
- Session 7 (Phase B exit) is merged to main as `a4861df` (PR #10). No failing tests.
- Open from Session 7: turn on Dependabot alerts (Shrish), confirm a docs-only branch skips `python`, `web`, `e2e`, `docker`. This branch is docs-only, so its CI run is that check.
- Cowork drafts sit uncommitted on main: `ARCHITECTURE.md`, `CONTRIBUTING.md`, `docs/README.md`, `docs/phase-c-decisions.md`, `docs/explanation/decisions/` (template, index, 0001 to 0010), `docs/how-to/` (4 guides), `docs/reference/` (glossary, environment, documentation-style). Also one added line each in `docs/design-notes.md` and `docs/roadmap.md`.
- Next step: session C0 from the session plan in `docs/phase-c-decisions.md`.

## Goal
- Every doc lives in its Diátaxis folder, with git history kept.
- The Cowork drafts and doc edits are committed.
- `README.md` is short. The run steps live in `docs/tutorials/getting-started.md`.
- Every path in CLAUDE.md, `.claude/commands`, `setup/claude-commands` and the docs resolves.

## Steps (in order, with file paths)
1. Create `feat/docs-structure` from main: `git switch -c feat/docs-structure`. The uncommitted drafts come along in the working tree. Main gets them only through the PR, because main only receives work through PRs.
2. Commit 1, "Add Cowork docs drafts": `git add` the drafts and the two edited docs listed in Context. No content change. This keeps Cowork's text separate from my edits in the diff.
3. Commit 2, "Move docs into Diátaxis folders": `git mv` only, with no content change, so git detects 100% renames and `git log --follow` works.
   - To `docs/product/`: roadmap, research-and-competitors, coaching-and-curriculum, growth-retention-and-monetization, user-journey-walkthrough, ml-plan, branding-deferred, architecture-stack-and-costs, design-notes, phase-b-decisions, phase-c-decisions, kickoff-prompt.
   - To `docs/reference/`: schema-v1.
   - To `docs/process/`: review-checklist, token-efficiency, issues-log, session-log.
   - `docs/engineering-quality-and-risks.md` goes to `docs/product/` (Decision 1, accepted).
4. Commit 3, "Fix doc paths and add getting-started tutorial":
   - Create `docs/tutorials/getting-started.md`. Move the README sections "Run locally", "Prerequisites", "Start the stack", "Run the tests" and "Full stack in Docker" into it, text unchanged except headings in sentence case.
   - `README.md`: drop the run sections and the CI section. Add a "Quick start" with the clone step, `cp .env.example .env` and a link to the tutorial (Review change 3). Cut the folder table to code folders and top-level files, plus one row for `docs/README.md` as the docs index. Point "Open decisions" to `docs/product/design-notes.md`. Update the Status line to "Phase C in progress". CI rules already live in `docs/how-to/add-a-ci-path-rule.md` and ADR 0009, so README links there.
   - `CLAUDE.md`: update the 8 paths in "Where things are" and the review-checklist path. Add one line: "Docs index: docs/README.md. Code map: ARCHITECTURE.md." Add one line for `docs/how-to/` and one for `docs/reference/glossary.md` (Review change 2). No other change.
   - `docs/product/phase-c-decisions.md`: add engineering-quality-and-risks to the `docs/product/` row of the "C0 move map" (Review change 1).
   - `.claude/commands/handoff.md` and `setup/claude-commands/handoff.md`: session-log, issues-log and design-notes paths. Both files stay identical.
   - `CONTRIBUTING.md` line 3: point to `docs/tutorials/getting-started.md`, not README "Run locally".
   - Path fixes inside moved docs: `product/architecture-stack-and-costs.md`, `product/design-notes.md`, `product/kickoff-prompt.md`, `product/phase-b-decisions.md`, `product/phase-c-decisions.md`, `product/roadmap.md`, `process/review-checklist.md`, `process/token-efficiency.md`, `process/issues-log.md`, `process/session-log.md`, `reference/schema-v1.md`. Replace old `docs/<name>.md` with the new path. Plain path text stays plain text. No new prose.
   - `plans/` is not changed (see Decision 2). `HANDOFF.md` is rewritten by /handoff at the end.
5. Run the link check (scratch script, see Done means). Fix every broken path it reports.
6. Run `uvx pre-commit run --all-files`. Fix any finding. If gitleaks or the link check flags a Cowork draft, log it in `docs/process/issues-log.md` and continue (Review change 4).
7. Add a dated line to `docs/product/design-notes.md`: the move, the engineering-quality destination, and the README split.
8. Push `feat/docs-structure`, open the PR (title "Session C0: docs structure"), confirm CI is green and only `secrets` and `lint` ran, then run /handoff.

## Files to create or change
- Create: `docs/tutorials/getting-started.md`. Scratch only, not committed: `<scratchpad>/check_links.py`.
- Commit unchanged (Cowork drafts): `ARCHITECTURE.md`, `CONTRIBUTING.md` (then one line fixed), `docs/README.md`, `docs/explanation/decisions/*`, `docs/how-to/*`, `docs/reference/{glossary,environment,documentation-style}.md`, `docs/phase-c-decisions.md`.
- Move: the 18 docs in step 3.
- Change: `README.md`, `CLAUDE.md`, `.claude/commands/handoff.md`, `setup/claude-commands/handoff.md`, `CONTRIBUTING.md`, the moved docs in step 4, `HANDOFF.md` (by /handoff).

## Tests (written first for chess logic)
- No chess logic and no code. The checks below replace tests.

## Done means (each check has a command and its expected result)
- Link check: `uv run python <scratchpad>/check_links.py` prints `0 broken`. The script uses the standard library only. It scans every `*.md` in the repo except `plans/`, `node_modules/` and `HANDOFF.md`. It checks two things:
  - Markdown links `](target)` that are not URLs resolve, relative to the file. Anchors are ignored.
  - Path text that starts with `docs/`, `setup/`, `tools/`, `diagrams/`, `.claude/` or `.github/` resolves from the repo root.
  - Known examples in `documentation-style.md` (`add-an-endpoint.md`, `0011-short-title.md`) are bare names, so the script does not check them.
- Old paths gone: `git grep -nE "docs/(roadmap|ml-plan|design-notes|session-log|issues-log|review-checklist|token-efficiency|schema-v1|phase-[bc]-decisions|architecture-stack-and-costs|engineering-quality-and-risks|kickoff-prompt|coaching-and-curriculum|growth-retention-and-monetization|research-and-competitors|user-journey-walkthrough|branding-deferred)\.md" -- ':!plans'` prints nothing.
- History kept: `git log --follow --oneline docs/product/roadmap.md` shows commits from before this session.
- Renames clean: `git show --stat HEAD~1` (commit 2) shows only renames with no line changes.
- Hooks: `uvx pre-commit run --all-files` passes.
- Command paths: every `docs/` path in `.claude/commands/handoff.md` exists (covered by the link check). `diff -r .claude/commands setup/claude-commands` prints nothing.
- CI: the PR run shows `python`, `web`, `e2e`, `docker` as skipped, `secrets` and `lint` green.

## Decisions for Shrish (plain language: options, recommendation, why)
1. Where does `docs/engineering-quality-and-risks.md` go? The move map leaves it out.
   - Options: `docs/product/` (with the other research docs) or `docs/process/` (how we work).
   - Recommendation: `docs/product/`. It is a research doc on product, legal and AI-coding risks, written with the other phase-1 research. The day-to-day rules from it already live in CLAUDE.md and the review checklist.
2. Do old records get the new paths?
   - Options: (a) update every file except `plans/`, (b) also leave the logs (`session-log`, `issues-log`, dated `design-notes` lines) untouched.
   - Recommendation: (a). Plans are frozen records of past sessions, so they keep old paths. The logs are read today, and a path in them should still open.
3. Commit the link check script or keep it in scratch?
   - Recommendation: scratch, like the Session 7 filter check. C1 adds the lint tools to pre-commit and CI, so it can choose a lasting link check with a reason. Committing it now is code for a later need.

## Risks and things out of scope
- PR size: the Cowork drafts are about 1,100 lines. My own changes are about 150 lines plus renames. Review commit by commit: commit 1 is Cowork text, commit 2 is renames only, commit 3 is mine.
- Out of scope: any prose rewrite of Cowork drafts or moved docs, Vale, ruff `D` rules, folder READMEs (all C1). `diagrams/`, `setup/`, `plans/`, `tools/` stay where they are.
- Writes to `.claude/commands/` may need a permission prompt. If denied, I stop and ask.
- gitleaks may flag text in the drafts. If it does, I report it and ask Cowork to reword. I do not skip the hook.
- If the link check finds a broken path inside a Cowork draft that the move does not explain, I log it in `docs/process/issues-log.md` for Cowork, not rewrite it, unless it is a plain path fix.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- None. New folders are under `docs/` only: `product/`, `process/`, `tutorials/` (as decided in `docs/phase-c-decisions.md`).

## Review (Cowork, 2026-10-21)
Verdict: approve with changes.

Checked: the three-commit split (drafts, pure renames, path fixes) is right and makes review easy. `.claude/commands/pickup.md`, `setup/plan-template.md`, `.github/` and app code hold no `docs/` paths. Only the two `handoff.md` files need edits, as planned. A docs-only branch is the right test of the Session 7 CI skip.

Required changes:
1. Decision 1: `docs/engineering-quality-and-risks.md` goes to `docs/product/`. Add it to the "C0 move map" table in `docs/product/phase-c-decisions.md` in commit 3, so the record matches what happened.
2. CLAUDE.md "Where things are": also add `docs/how-to/` and `docs/reference/glossary.md` (one line each). These are the two places a build session needs most.
3. In the README Quick start, keep the clone, `cp .env.example .env` and `docs/tutorials/getting-started.md` link. A reader must still reach a running stack from README in two clicks.
4. If gitleaks or the link check flags a Cowork draft, log it in `docs/process/issues-log.md` and continue with the rest. Do not stop the session for it.

Decisions: accept all 3 as recommended.

Notes:
- Shrish: the claude.ai project instructions name `docs/token-efficiency.md` and `docs/design-notes.md`. After merge, update them to `docs/process/token-efficiency.md` and `docs/product/design-notes.md`. Claude Code cannot edit them.
- PR size over 400 lines is fine here. Commit 1 is Cowork text and commit 2 is renames.
