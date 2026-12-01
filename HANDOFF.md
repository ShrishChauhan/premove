# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-01
- Task: skill tree proposal docs. No plan file: docs-only task given directly by Shrish.
- Branch: docs/skill-tree (PR #100, base main)
- Status: done. CI green (lint, secrets, changes pass. Code jobs skip on docs-only).

## Done
- `docs/product/skill-tree-design.md`: proposal v3 committed, not decided. Section 15 heading now "Doc updates (applied 2026-12-01)". Section 6 long sentence split.
- `docs/product/design-notes.md`: (Dec 1) line for the proposal.
- `docs/product/architecture-stack-and-costs.md`: Maia license line replaced with section 14 facts (Maia-1 GPL-3.0, Maia-2 MIT without weights, Maia-3 AGPL-3.0).
- `docs/README.md`: "Open proposals" line below the folder table.
- `docs/product/coach-and-scale-design.md`: new section 4.3 Long session (proposed).
- `docs/process/issues-log.md`: System V aliases line (PR #99) now answered, Cowork accepted it.

## In progress (exact stopping point)
- None. PR #100 waits for Cowork review.

## Decisions made
- Branch named `docs/skill-tree` as Shrish asked, not `feat/`.
- The docs/README.md table lists folders only. The proposal entry sits below it.

## Open problems / failing tests
- No failing tests.
- Issues: docs/process/issues-log.md, 2026-12-01 Skill tree docs, 1 open line ("lesson" term).
- `Claude outputs/` stays untracked, not committed.

## Tests
- Docs only. Vale via pre-commit: 0 errors. No warnings on changed lines in existing docs.
- `skill-tree-design.md`: 5 Premove.Terms warnings for "lesson" remain.

## Next step (first thing the next session does)
1. Cowork reviews `git diff main...docs/skill-tree`.
2. Shrish merges with tools/merge-pr.ps1.
3. Shrish answers the section 13 decisions in skill-tree-design.md.
