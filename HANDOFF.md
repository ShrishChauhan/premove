# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-02
- Task: docs only. Maia license facts, Phase F docs, D7 deferral. No plan file (docs-only task from Shrish's prompt).
- Branch: feat/docs-licenses-phase-f. PR #123 open.
- Status: done. Waits for Cowork diff review and merge.

## Done
- Committed `docs/product/chesscom-design.md` and `docs/product/phase-f-decisions.md` as drafted.
- `architecture-stack-and-costs.md` license audit: new Maia line. Maia-2 checkpoints MIT (author email, Dec 1). Maia-3 AGPL-3.0, Maia-2 only. Piece-set check kept.
- `skill-tree-design.md` section 14 rewritten with the email facts. Axis dependency and level 5 lines no longer wait on the license.
- `design-notes.md`: Dec 1 Maia license line.
- `phase-f-decisions.md`: Decision 8, D7 deferred to after the soft launch.
- Committed `plans/d7-transfer-check-and-polished-goblet-of-873e0de3-...md`. Decision 8 cites its Cowork review.

## In progress (exact stopping point)
- None.

## Decisions made
- Premove uses Maia-2 only. Keep the copyright notice and LICENSE text with the ONNX weights.
- D7 waits until after the soft launch (Cowork review, Decision 5 Option B).

## Open problems / failing tests
- No failing tests.
- Issues: docs/process/issues-log.md, 2026-12-02 docs licenses, 1 line (D7 plan file committed).

## Tests
- No code touched. Pre-commit (gitleaks, vale) passed. Vale warnings are on pre-existing lines only.

## Next step (first thing the next session does)
1. After Shrish merges #123: F1 runs in Cowork and Claude Design (no branch).
2. Then /pickup F2 `feat/design-landing-report` from main.
