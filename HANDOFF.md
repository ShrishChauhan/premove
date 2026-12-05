# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-05
- Task: F2a, landing, sign-in and guest upload to Premove Design System v1. Plan: `plans/pasted-content-id-b96a-pickup-serene-riddle-of-8ee496bc-7521-4b0b-a007-53d5f21988a8.md`.
- Branch: feat/design-landing-report. PR #138 open, CI green.
- Status: done. Waits for Cowork diff review and merge.

## Done
- `web/app/horizon.tsx`: `Horizon` (SVG, v1 projection `project`, `quad`) and `ROUTE` b1 to b6. Final frame only. Test first: `horizon.test.tsx`.
- `web/app/globals.css`: `--pm-*` tokens from the v1 token card. Dark only. `.btn-primary`, `.btn-secondary`, `.field`, `.link`, `.eyebrow`, `.notice`, `hz-*` classes. Provisional block: error colour, focus ring, disabled.
- `web/app/layout.tsx`: Outfit 700 and Manrope 400/600 via `next/font/google`. `viewport` dark, theme colour.
- `page.tsx`, `sign-in.tsx`, `report-links.tsx`, `guest-upload.tsx` restyled. Test ids, labels and messages unchanged.
- Pieces: `docs/design/chess-set/` committed, copied to `web/public/pieces/`.
- CI: "Purple only through tokens" step in the web job. `web/e2e/screenshots.spec.ts` at 390 px, artifact `landing-screenshots-390px`.
- Docs: phase-f F2 and F8 rows, glossary Horizon, chess-set README, design-notes line.

## In progress (exact stopping point)
- None.

## Decisions made
- Decisions 1 to 6 as recommended. h1 stays "Premove". The kept subline sits under it.
- v1 replaced: type scale, radii (controls 14 px, not a 32 px pill), spacing, input and secondary styles.
- Horizon follows the v1 SVG projection, not the planned CSS grid tilt.

## Open problems / failing tests
- No failing tests.
- Issues: docs/process/issues-log.md, 2026-12-05 design-landing-report, 3 lines.

## Tests
- Local: eslint, tsc, format:check clean. Web vitest app/ 145 passed.
- CI on #138 green: web, e2e, docker, lint, secrets, python, ml.

## Next step (first thing the next session does)
1. Cowork reviews `git diff main...feat/design-landing-report` and the screenshot artifact.
2. Shrish merges #138 with tools/merge-pr.ps1. Then /pickup F2b on `feat/design-report`.
