# Plan: F4 polish pass (motion, accessibility, small fixes)

- Status: draft
- Session: Phase F, F4
- Task: Horizon trace motion with reduced motion, live regions, separate focus and frame layers, report picker overlay radio, three small fixes from the issues log
- Branch: feat/design-motion (new, from main at 8687f46. `gh pr view 141` shows MERGED)
- Date: 2026-12-06

## Context
- The F4 row in `docs/product/phase-f-decisions.md` is "Motion, reduced motion, accessibility pass". Exit: guidelines review passes.
- F2 and F3 left F4 lines open in `docs/process/issues-log.md`. This session closes them.
- `web/package.json` has no Motion package and `next.config` has no ViewTransition flag. So the trace uses plain CSS. No new dependency.

## Open F4 lines in the issues log (and ones the request missed)
Requested and covered:
1. design-report: Cancel stays visible and disabled when idle.
2. design-report: report-kind tag shows raw "full" or "partial".
3. design-report: report status line has no live region.
4. design-session: board coordinates use a fixed 10 px font, not 22% of the square.
5. design-session: item status lines have no live region.
6. design-session-end: focus and selection frame share one box-shadow (line 411).
7. design-session-end: report site picker uses sr-only radios (lines 414 and 415, same issue).

Missed by the request, related to F4:
8. design-session: "A selected square that is also the last move shows the frame, not the hatch. Focus replaces the frame shadow." The focus half closes with item 6. The hatch half still needs a Cowork call. Not changed here.
9. design-landing-report (Dec 5): "Error colour, focus ring and disabled state are not on the v1 token card." `globals.css` already has them from the v1 States section. Mark it fixed with that note.
10. design-landing-report (Dec 5): "The v1 horizon uses faint white squares, not Slate." Still a Cowork confirm. The trace does not change colours.
11. Not in the log: the roadmap line names "page transitions". See Decision 3.
12. Not in the log: the session intro line "Loading the engine" has no live region. Cheap to add with item 5. Included.

## Goal
- The knight route draws itself once on the landing and the session end screen. With reduced motion it shows the final frame at once.
- Screen readers hear item status and report status changes.
- A focused, selected board square shows both the focus ring and the frame.
- The report site picker uses the clear overlay radio from setup.
- Cancel shows only while a report runs. The kind tag reads "Full report" or "Partial report". Coordinates scale with the square.

## Steps (in order, with file paths)
1. `git switch main && git pull --ff-only && git switch -c feat/design-motion`.
2. Tests first, `web/app/horizon.test.tsx`: lit route marks and lit steps carry class `hz-trace` and a `--hz-i` style equal to their route index. Unlit ones carry neither. Run: fails.
3. `web/app/horizon.tsx`: add `className="hz-trace"` and `style={{ "--hz-i": i }}` to each lit `<g>` (marks use index i, step i uses i). Remove the "trace-once motion comes later (F4)" docstring line. Describe the motion instead.
4. `web/app/globals.css`, horizon section:
   - `@keyframes hz-in { from { opacity: 0; } }`.
   - Inside `@media (prefers-reduced-motion: no-preference)`: `.hz-trace { animation: hz-in 220ms ease-out backwards; animation-delay: calc(150ms + var(--hz-i) * 90ms); }`.
   - Why opacity, not a stroke draw: `design-approach.md` allows only transform and opacity. Each fade is 220 ms, under the 300 ms rule. Eight stops in a row read as a trace (about 0.9 s in all).
   - Why the media query wraps the animation: no motion is the default. Reduced motion and old browsers get the final frame, as `design-brief.md` asks.
   - CSS animations run once per mount. The landing traces on load. The end screen traces when it mounts. No JS, so the server render stays the final frame.
5. Tests first, `web/app/session/item-player.test.tsx`: the status wrapper has `role="status"` and shows "Checking your move" after a move. Run: fails.
6. `web/app/session/item-player.tsx`: add `role="status"` to the always-mounted `label-muted` div around "Opponent played", "Analyzing the position", "Checking your move", "Finding a hint". It stays mounted, so changes are announced. `session-run.tsx`: `role="status"` on the "Loading the engine" line's wrapper (item 12).
7. Tests first, `web/app/report/report-client.test.tsx`:
   - Idle: no Cancel button (`queryByRole("button", { name: "Cancel" })` is null).
   - While a run is pending: Cancel is shown. After Cancel: Cancel is gone and Analyze has focus.
   - A `role="status"` region reads "Fetching games from Lichess" during the fetch and "Done" at the end. It never holds move counts.
   - A saved full report shows the kind tag "Full report" (replaces the `toBe("full")` check on line 98).
   - The site radios have class `opacity-0` and are not `sr-only`.
   Run: fails.
8. `web/app/report/report-client.tsx`:
   - Site picker: label `pill relative`, input `absolute inset-0 cursor-pointer appearance-none opacity-0`, same as `setup-form.tsx:94-99`. Update the comment.
   - Cancel: render only when `running`. A `cancelled` ref and an Analyze `ref`: when the run ends after a Cancel click, focus Analyze. Without this, focus falls to the page body when Cancel unmounts.
   - Live region: a new `announceText(state, site)` gives phase words only: "Fetching games from X", "Analyzing your games", "Done" (or "Done. N moves failed"), "Cancelled". Empty for null and error (the error already has `role="alert"`). Render it in `<p role="status" className="sr-only">`. The visible `report-status` line stays as is, not live. See Decision 1.
   - Kind tag: `KIND_LABEL = { full: "Full report", partial: "Partial report" }`. Add `data-kind={shown.kind}` so tests can still read the raw kind.
9. e2e text updates: `web/e2e/report-flow.spec.ts` lines 59 and 80, `web/e2e/chesscom-guest.spec.ts` lines 136 and 143: `toHaveText("full")` becomes `toHaveAttribute("data-kind", "full")`. The attribute check keeps the e2e tests free of copy.
10. `web/app/globals.css`, board section:
    - Coordinates: `.board { container-type: inline-size; }`. `.board-rank, .board-file` font size `2.75cqi` (22% of one eighth of the board width). At 390 px the board is about 342 px, so the font is about 9.4 px.
    - Focus layer: move the focus ring from the square's box-shadow to `.board-square:focus-visible::before` (absolute, `inset: 0`, `z-index: 1`, `pointer-events: none`, same two inset rings). It now sits over the piece and the frame. `::after` stays for move dots and capture rings.
    - Frame under focus: `.board-square[aria-pressed="true"]:focus-visible` moves the frame inward: `inset 0 0 0 7px var(--pm-text), inset 0 0 0 8px var(--pm-select-line)`. The ring covers 0 to 4 px, so 4 to 8 px of frame stays visible.
    - Update the layer comment at the top of the board section.
11. `web/e2e/screenshots.spec.ts`:
    - `test.use({ viewport: ..., reducedMotion: "reduce" })`, so PNGs show the final horizon frame.
    - After the `session-focus-corner.png` shot, press Shift+Tab four times back to d1 (picked rook). Expect it focused. Save `session-focus-selected.png` from the board.
12. New `web/e2e/motion.spec.ts` (two tests, landing only, no sign-in):
    - Default: the `[data-route="b1"]` group has computed `animation-name` "hz-in".
    - `test.use({ reducedMotion: "reduce" })` in a `describe`: `animation-name` is "none" and computed `opacity` is "1".
    - jsdom cannot evaluate media queries, so this check lives in e2e.
13. Docs: `docs/process/issues-log.md` marks items 1 to 7, 9 and the focus half of 8 as fixed with the branch name. Add a line for anything found while building. `docs/product/phase-f-decisions.md` F4 row: add the result.
14. Local checks (step "Done means"). Commit in three commits: motion, accessibility, small fixes plus docs.
15. Push `feat/design-motion`, open the PR, confirm CI is green, run /handoff.

## Files to create or change
- `web/app/horizon.tsx`, `web/app/horizon.test.tsx`
- `web/app/globals.css`
- `web/app/session/item-player.tsx`, `web/app/session/item-player.test.tsx`, `web/app/session/session-run.tsx`
- `web/app/report/report-client.tsx`, `web/app/report/report-client.test.tsx`
- `web/e2e/report-flow.spec.ts`, `web/e2e/chesscom-guest.spec.ts`, `web/e2e/screenshots.spec.ts`
- New: `web/e2e/motion.spec.ts`
- `docs/process/issues-log.md`, `docs/product/phase-f-decisions.md`
- Estimate: about 230 changed lines. One PR, no split.

## Tests (written first for chess logic)
- No chess logic changes. Unit tests still come first for the horizon, item player and report client (steps 2, 5, 7).
- e2e: `motion.spec.ts` new. `screenshots.spec.ts` one new PNG. Report and Chess.com specs switch to `data-kind`.

## Done means (each check has a command and its expected result)
- `npm run test --silent -w web -- app` passes, including the new horizon, item player and report client tests.
- `npm run lint -w web`, `npm run typecheck -w web`, `npm run format:check -w web`: clean.
- `rg -n "sr-only" web/app/report/report-client.tsx` shows only the legend and the new status line.
- CI green on the PR: web, e2e (incl. `motion.spec.ts`), docker, lint, secrets.
- CI artifact: `session-focus-selected.png` shows the white ring with the frame inside it. Coordinates look about 22% of a square in `session-item.png`. `landing-signed-out.png` and `session-end.png` show the full route.
- Cowork runs the web interface guidelines review on the diff (F4 exit test).

## Docs (what this change updates: docstrings, reference, how-to, ADR, README, glossary)
- `Horizon` docstring: describes the trace and reduced motion.
- `announceText` docstring: why it holds phase words only.
- Board CSS layer comment.
- `issues-log.md` and the F4 row in `phase-f-decisions.md`.

## Decisions for Shrish (plain language: options, recommendation, why)
1. Report status for screen readers.
   - A: make the visible line live. It changes on every analyzed move, so a screen reader talks nonstop.
   - B (recommended): a hidden live line with phase words only (fetching, analyzing, done, cancelled). The visible line keeps the counts.
2. Trace style.
   - A (recommended): each stop fades in after the one before (opacity only). Follows the motion rules.
   - B: the line draws along its length (`stroke-dashoffset`). Looks more like drawing, but breaks the "transform and opacity only" rule.
3. Page transitions (roadmap line, not in this request).
   - Recommend leaving them out of F4. React `<ViewTransition>` in Next needs an experimental flag, and the request did not ask for it. Log it as open for a later pass.
4. Cancel focus. Recommend moving focus to Analyze after a Cancel click (step 8). The other choice leaves focus on the page body, which screen reader users notice.

## Risks and things out of scope
- Out of scope: the hatch versus frame order on a selected last-move square (item 8, second half). The horizon square colour (item 10). Page transitions. Copy pass.
- `cqi` units need Chrome 105 and Safari 16. Older browsers fall back to the inherited font size. The PWA targets current phones, so this is fine.
- A Playwright screenshot during a running animation would catch a half-drawn route. `reducedMotion: "reduce"` in `screenshots.spec.ts` prevents it.
- The hidden status region adds a second copy of the phase in the reading order. It is short and only says the phase.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- None. CSS keyframes cover the trace. Motion is not installed, and the plan does not add it.

## Review (Cowork, 2026-12-06)

Verdict: approved with 2 required changes. Build may start.

### Decisions (recommended answers, for Shrish to confirm)
1. Hidden live line with phase words only. Yes. A live line that changes per move makes a screen reader talk nonstop.
2. Opacity trace. Yes. It keeps the transform and opacity rule.
3. Page transitions stay out of F4. Yes. Log them as open.
4. Focus moves to Analyze after Cancel. Yes. Only when focus was on Cancel at the time.

### Cowork calls on the two open confirms
- Item 8, hatch versus frame: close it as accepted. A user can only pick their own piece. The last move squares hold the opponent's piece or nothing. Refutation boards are read-only. So the overlap almost never shows.
- Item 10, horizon squares: the v1 faint white squares are the source of truth. Close it if `horizon.tsx` already draws them. If it draws Slate, log it for a later pass. Do not change colours in F4.

### Required changes
1. **Trace order.** A step must appear between its two marks, not with the first. Step i gets delay `calc(150ms + (var(--hz-i) + 0.5) * 90ms)`. Marks keep `i * 90ms`. Add a `--hz-i` test that tells marks and steps apart, or use a separate `--hz-d` for the step offset.
2. **Coordinate floor.** `2.75cqi` gives about 7.5 px on a 320 px phone. Use `clamp(8px, 2.75cqi, 12px)`.

### Notes (not blocking)
- `animation-fill-mode: backwards` hides each stop during its delay. Keep it.
- The F4 exit is the web interface guidelines review. Cowork runs it on the PR diff.
- Stage named paths only. Commits carry Shrish's name only.
