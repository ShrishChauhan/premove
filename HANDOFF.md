# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-06
- Task: F3a, session board and play screens to Premove Design System v1. Plan: `plans/pasted-content-id-5736-pickup-snoopy-karp-of-dc54eff9-bf83-4a2f-ab5a-4ed9016a774b.md`.
- Branch: feat/design-session. PR #140 open, CI green.
- Status: done. Waits for Cowork diff review and merge.

## Done
- `web/app/globals.css`: v1 States tokens (`--pm-error`, `--pm-focus*`, `--pm-disabled-*`, hover, pressed), `--pm-field-edge` renamed `--pm-input-edge`. New `.notice-error`, `.error-text`, `.pill`, `.label-muted`, `.field` focus and invalid. "Session board" CSS: hatch, frame, dots, rings, check wedges, inset focus ring.
- `web/app/session/board.tsx`: `isDark`, `targetsOf` (flags `c` or `e`), `checkedKing`. Squares get `data-piece`, `data-shade`, `data-target`, `data-check`, piece `<img alt="">`, `aria-hidden` coordinates. Tests first in `board.test.tsx`.
- `refutation.test.tsx`: Qh5+ step marks the e8 king.
- `leak-board.tsx` reuses `isDark`. Report pills use `.pill`, report and sign-in errors `.notice-error`, guest upload error `.error-text`.
- Screens: `session/page.tsx`, `session-run.tsx` (`Segments`, intro), `item-player.tsx`, `refutation.tsx`, `concept-card.tsx`.
- E2E: `e2e/guest-seed.ts` shared by `guest-session.spec.ts` and `screenshots.spec.ts`. New PNGs: `session-intro`, `session-item`, `session-focus` (f1 light), `session-focus-dark` (e1), `session-focus-corner` (h1).
- Docs: phase-f F3 row split into F3a and F3b. design-notes dated line.

## In progress (exact stopping point)
- None.

## Decisions made
- Decisions 1 to 5 as recommended (Shrish approved). Required changes 1 to 3 applied.
- Square focus is an inset ring, not an outer shadow with z-index. Nothing can clip it.

## Open problems / failing tests
- No failing tests.
- Issues: docs/process/issues-log.md, 2026-12-06 design-session, 5 lines.

## Tests
- Local: lint, typecheck, format:check clean. Vitest app/session app/report app/horizon.test.tsx: 11 files, 102 passed.
- CI on #140 green: web, e2e, docker, lint, secrets. Artifact `landing-screenshots-390px` holds all five session PNGs.

## Next step (first thing the next session does)
1. Cowork reviews `git diff main...feat/design-session` and the session PNGs against v1 screens 03 and 04.
2. Shrish merges #140 with tools/merge-pr.ps1. Then /pickup F3b on `feat/design-session-end`.
