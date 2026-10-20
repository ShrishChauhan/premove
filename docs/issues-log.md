# Issues Log
Claude Code appends issues raised in a session at /handoff. Cowork reviews them and sets the status.
Format: `date | session | issue | status (open, answered, fixed, wontfix) | note`
## Open
2026-10-20 | Session 1 | gitleaks-system hook in v8.30.1 needs `pass_filenames: false` (upstream omits it) | fixed | Set in .pre-commit-config.yaml
2026-10-20 | Session 1 | gitleaks generic-api-key rule flagged the Data row in docs/architecture-stack-and-costs.md | fixed | Line reworded, facts unchanged
2026-10-20 | Session 1 | Claude Code added Co-Authored-By trailers to all 5 commits | fixed | Trailers stripped, both branches force-pushed by Shrish
2026-10-20 | Session 1 | HANDOFF.md quoted the phrase that trips generic-api-key, so the commit failed | fixed | Line reworded. Describe flagged phrases, never quote them
2026-10-20 | Session 1 | Amending the root commit failed: it has no .pre-commit-config.yaml | fixed | Used PRE_COMMIT_ALLOW_NO_CONFIG=1 for that amend only. Cowork: confirm this is acceptable
2026-10-20 | Session 1 | Write(./.env) deny rule is invalid in Claude Code settings | fixed | Cowork removed it. Edit(./.env) stays
2026-10-20 | Session 1 | Claude Code still injects a Co-Authored-By instruction despite attribution off in settings | open | CLAUDE.md rule held. Check after restart that settings load
2026-10-20 | Session 1 | ruff is not installed in the uv .venv, so uv run ruff fails | open | pre-commit ruff hooks pass. Decide if ruff joins dev deps
## Closed
