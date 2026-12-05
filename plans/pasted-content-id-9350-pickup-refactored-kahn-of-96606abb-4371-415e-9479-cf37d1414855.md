# F2b: Report page to Premove Design System v1

- Status: draft
- Session: F2b (Phase F, `docs/product/phase-f-decisions.md` row F2)
- Task: Restyle the report page and render the report as cards, with a static Slate board for the leak position.
- Branch: `feat/design-report`, from main. `gh pr view 138` shows MERGED (2026-12-05 13:07 UTC).
- Date: 2026-12-05
- Parent plan: `plans/pasted-content-id-b96a-pickup-serene-riddle-of-8ee496bc-7521-4b0b-a007-53d5f21988a8.md`, F2b section and its Cowork Review.

## Where we stopped (from HANDOFF.md)
- F2a merged as #138: tokens, fonts, pieces in `web/public/pieces/`, horizon, landing, sign-in, guest upload.
- No failing tests. The issues log has 3 F2a lines.
- Provisional error colour, focus ring and disabled style stay in `globals.css`. Cowork adds them to the design system before F3.
- Next step: F2b on `feat/design-report`.

## Goal
- `/report` uses the v1 look: `--pm-*` tokens, Outfit and Manrope, `.field`, `.btn-primary`, `.btn-secondary`, `.notice`, `.eyebrow`.
- Restyle the site choice, username form, status, error, partial, saved and session-link states. No behaviour change.
- Replace the raw JSON `<pre>` with report cards: summary, biggest leak with a static board, style, clock, your areas.
- Decision 6 (approved): a `report-summary` test id replaces `report-json`.
- Landing keeps the v1 horizon (faint squares). F2b does not touch `horizon.tsx` or `page.tsx` at the root.
- `web/e2e/screenshots.spec.ts` adds the report page at 390 px.

## Design source
v1 has no report screen. F2b builds the cards from v1 parts (`Premove Design System v1.dc.html`):
- Form: screen 01 Landing. Muted 13 px label, `.field`, primary button 56 px.
- Leak card: screen 03 Session intro. Muted Outfit "Your biggest leak:", big Outfit count, Outfit line "pieces left hanging in 21 of 46 games". The golden report fixture has these exact numbers.
- Stat cards: screen 14. `--pm-surface` panel, 18 px radius, 14 x 16 px padding, Outfit 30 px value, muted 13 px text.
- Rows: screen 13. Label left, value right, `--pm-line` dividers.
- Board: Slate squares `--pm-board-light` / `--pm-board-dark`, pieces from `/pieces/{w,b}{K..P}.svg`.
- Purple: only the one primary button. The board has no purple mark in F2b. Pieces and text stay black and white.

## Steps (in order, with file paths)
1. `git checkout main && git pull && git checkout -b feat/design-report`.
2. Test first. New `web/lib/report/format.ts` with `rateText(rate)` and `percent(rate)`. A rate with `enough: false` returns "Not enough data yet". Otherwise "34%" and "120 of 350". Test: `web/lib/report/format.test.ts`.
3. `web/app/session/board.tsx`: export the existing `cells` function and `Cell` type. No other change. The leak board reuses it, so square labels match the session board.
4. Test first. New `web/app/report/leak-board.tsx`: a server-safe component, `{ fen, color }`. 8 x 8 CSS grid, Slate squares, `<img>` pieces with `alt=""`, `role="img"` on the grid with an `aria-label` such as "Position, Black to move". Orientation follows the user's colour. Test `leak-board.test.tsx`: 64 squares, the right piece images on the golden FEN, black orientation puts h1 top-left, the label.
5. Test first. New `web/app/report/report-cards.tsx`: `ReportCards({ report })`.
   - Summary row (`data-testid="report-summary"`): games, positions, and the leak count, as three stats like the landing design.
   - Leak card: eyebrow "Your biggest leak", Outfit count of moves, a line from a fixed `LEAK_TEXT` map (for example "pieces left hanging in 21 of 46 games"), `LeakBoard` and "Black to move. Find the move you missed." No leak qualifies: "No habit repeats often enough to call it a leak yet."
   - Style card: critical share, and error rate in open, closed and mixed centres.
   - Clock card: rushed critical moves, blunders under 30 s against blunders with time.
   - Your areas card: error rate per area, plus measured strongest and weakest. No self-rating UI (out of scope).
   - Each rate goes through `rateText`, so a thin sample says so.
   - Test `report-cards.test.tsx` on `packages/chess-core/fixtures/golden-report.json`: summary text, leak line "27" and "21 of 46 games", a not-enough rate shows the fallback, no leak shows the fallback line.
6. `web/app/report/report-client.tsx` restyle:
   - Header: `Premove` wordmark as a link home, Outfit h1 "Your report".
   - Site choice: two radio pills in a `fieldset`, the checked one in `--pm-text` fill with base text. Native radios stay, visually hidden, so labels and keyboard use stay.
   - Muted label, `.field` input, Analyze as `.btn-primary` full width, Cancel as `.btn-secondary`.
   - Status in muted text. Error in a `.notice` with the provisional `--pm-error` edge, `role="alert"` kept. Partial and saved lines in muted 13 px text.
   - "Play your first session" becomes the primary link once ready. Analyze turns `.btn-secondary` then (Decision 1).
   - `report-kind` stays a small muted tag. Its text stays `full` or `partial`, since e2e checks it. See Risks.
   - Replace the `<pre data-testid="report-json">` with `<ReportCards report={shown.report} />`.
   - Every other test id, label, message and handler stays.
7. `web/app/report/page.tsx`: styled loading fallback. Docstring says F2b, not C7a.
8. `web/app/report/report-client.test.tsx`: keep the 4 tests. Fix only queries that the new markup moves. Add one test: a saved full report renders `report-summary`.
9. `web/e2e/report-flow.spec.ts` (Decision 2): read the saved report from IndexedDB with `page.evaluate` for the sample checks. Compare `report-summary` text before and after the reload in place of `report-json`.
10. `web/e2e/screenshots.spec.ts`: new test "report at 390 px". Open `/report?site=lichess&user=thibault`, save `report-empty.png`. Write the golden report into IndexedDB (`premove`, store `reports`, key `thibault`, `version: 1`, `kind: "full"`) with `page.evaluate`. Reload, wait for `report-summary`, save `report-full.png` full page. No engine run, so it stays fast in CI.
11. Run the checks in "Done means". Run the anti-slop checklist and the web interface guidelines review on the diff. Record results in the PR body.
12. Push `feat/design-report`, open the PR, confirm CI is green, run /handoff.

## Files to create or change
- Create: `web/lib/report/format.ts`, `web/lib/report/format.test.ts`, `web/app/report/leak-board.tsx`, `web/app/report/leak-board.test.tsx`, `web/app/report/report-cards.tsx`, `web/app/report/report-cards.test.tsx`.
- Change: `web/app/report/report-client.tsx`, `web/app/report/report-client.test.tsx`, `web/app/report/page.tsx`, `web/app/session/board.tsx` (export only), `web/e2e/report-flow.spec.ts`, `web/e2e/screenshots.spec.ts`.
- Maybe: `web/app/globals.css`, only for a `.card` class (surface, 18 px radius, padding) if three or more places use it.
- Not changed: `web/app/page.tsx`, `horizon.tsx`, session screens (F3), `packages/chess-core`.
- Estimate: about 380 source lines, tests excluded. One PR.

## Tests (written first for chess logic)
- `format.test.ts`: enough and not-enough rates, 0 of 0, rounding.
- `leak-board.test.tsx`: piece placement and orientation from a FEN (chess logic, written first).
- `report-cards.test.tsx`: golden report cards, no-leak fallback, thin-sample fallback.
- `report-client.test.tsx`: existing 4 plus the saved-report summary.
- E2E in CI: `report-flow.spec.ts`, `chesscom-guest.spec.ts` (uses `report-kind`), `screenshots.spec.ts`.

## Done means (each check has a command and its expected result)
- `cd web && npm run lint` exits 0.
- `cd web && npm run typecheck` exits 0.
- `cd web && npm test -- --run app/ lib/report/` all pass.
- `cd web && npm run format:check` exits 0.
- `grep -rn "report-json" web/` finds nothing.
- `grep -c "btn-primary" web/app/report/report-client.tsx` shows the one conditional class pair, so one primary per state.
- CI "Purple only through tokens" step passes.
- CI on the PR: web, e2e, lint, secrets green. Artifact `landing-screenshots-390px` holds `report-empty.png` and `report-full.png`.

## Docs (what this change updates)
- Docstrings: `ReportClient` (no longer "without visual design"), `ReportPage`, new components.
- `docs/product/phase-f-decisions.md`: F2 row result line, F2b done.
- No glossary change. "Leak" is already a project term.

## Decisions for Shrish (plain language: options, recommendation, why)
1. **Primary button after the report.** Analyze stays primary, or "Play your first session" takes over once ready. Recommend the switch. One purple button per screen, and the session is the next step.
2. **E2E sample checks without `report-json`.** Read the saved report from IndexedDB in the test, or print engine and Lichess counts on the page. Recommend IndexedDB. Users do not need those counts, and the store is what a reload shows.
3. **Leak board reveals the answer?** Static position only, or also an arrow for the best move. Recommend position only, with "Find the move you missed." The first session trains it, and F2b has no solve flow (C8 interactive board stays later).
4. **Reuse the session board's `cells`.** Export it from `web/app/session/board.tsx`, or copy it. Recommend the export. One square model, and F3 restyles that file anyway.

## Risks and things out of scope
- Risk: `report-kind` text. E2E checks it equals "full". Keep the element text `full` / `partial`, styled as a small muted tag. A friendlier label waits for a test change in a later session.
- Risk: v1 has no report screen. The cards combine v1 parts. Cowork reviews the screenshot artifact.
- Risk: card copy for rates is new. Each line states a count with its total, never a claim on a thin sample.
- Out of scope: share card PNG, self-rating taps, interactive solve board (C8 items), loader and motion (F4), landing and horizon, session screens (F3), design-system additions for error, focus and disabled (Cowork, before F3).

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- None. The board uses `chess.js` (already a web dependency) through the existing `cells` function and the piece SVGs from F2a.

## Review (Cowork, 2026-12-05)

Verdict: approved. No required changes. Build F2b.

### Decisions
- 1: switch the primary to "Play your first session" once the report is ready. Agreed.
- 2: read the saved report from IndexedDB in e2e. Agreed.
- 3: position only, with "Find the move you missed." Agreed. The first session reveals it.
- 4: export `cells` from the session board. Agreed.

### Notes, not blocking
- Every rate line names its count and total ("27 in 21 of 46 games"). Keep that as a rule in a code comment beside the card copy, so F3 follows it.
- Use alt text on the board image that names the side to move and the leak, not "chess board".
- Cowork adds error, focus and disabled states to Premove Design System v1 before F3.
