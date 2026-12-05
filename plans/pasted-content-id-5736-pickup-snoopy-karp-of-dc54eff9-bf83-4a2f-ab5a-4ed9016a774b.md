# F3a: session board and play screens to Premove Design System v1

- Status: approved, built on feat/design-session
- Session: F3a (Phase F, first half of F3)
- Task: Restyle the session board, the intro and play screens, and replace F2a's provisional error, focus and disabled styles with the v1 States tokens.
- Branch: feat/design-session (from main, after #139 merged on 2026-12-05)
- Date: 2026-12-06

## Context
- F3 in `docs/product/phase-f-decisions.md` covers the session, end screen and setup screens.
- The session screens are still unstyled. `board.tsx` says "Unstyled: C6b adds the look" and shows FEN letters as text.
- F2a left three provisional styles in `web/app/globals.css`: error colour, focus ring, 50% opacity disabled.
- The newest export (`docs/design/claude-design-2026-12-05-states/.../Premove Design System v1.dc.html`) now defines them in its States section.
- It also fixes the round 2 board states and the session story screens 03 to 07.

## Size and split (decided up front)
- #138 changed about 450 source lines (CSS, horizon, landing). #139 changed about 500 with tests.
- Full F3 estimate: about 650 changed lines. That is over 400, so F3 splits in two:
  - **F3a (this plan), `feat/design-session`**: tokens and States, the board, intro, play, refutation, concept card. About 420 lines with tests.
  - **F3b (next session), `feat/design-session-end`**: end screen with the horizon route lit per solved item, push prompt, the session message screens in `session-client.tsx`, and setup. About 300 lines.
- F3b branches from main after F3a merges. No stacked PRs.

## Goal
- The session board uses the approved pieces on Slate with the round 2 states that the current behaviour can show.
- Intro and play screens follow v1 screens 03 and 04.
- Error, focus, disabled, hover and pressed use the States tokens everywhere F2a and F2b used provisional styles.
- Behaviour stays the same. Every existing unit and e2e test passes with selector changes only where the markup changes.

## What maps to current behaviour (and what does not)
| v1 board state | Current behaviour | F3a |
|---|---|---|
| Hatched last move | `lastMove` prop (refutation stepper) | Style it |
| Selected frame | `aria-pressed` on the picked square | Style it |
| Legal dots, capture rings | Board already computes legal targets on tap | Show them for the picked piece. Display only |
| Muted red check | Readable from the FEN (`chess.inCheck()`) | Show it on the king of the side to move |
| Purple premove, dashed origin, badge | No premove feature exists | Later. Needs premove behaviour first |
| Soft white hint arrow | Hints are text only (`lib/session/hints.ts`) | Later. Needs a hint square from the engine |
| Solved screen ("Solved. +63") | An item ends and advances at once | Later. New screen means new behaviour |
| Swipe-up explanation sheet, story swipes, × close | None | Later. Gestures are behaviour, F4 or after |

## Steps (in order, with file paths)
1. `git switch main && git pull --ff-only`, then `git switch -c feat/design-session`.
2. **Tokens and States** in `web/app/globals.css`:
   - Add `--pm-error: #bb6d67` (replaces the oklch value, same hue), `--pm-focus: #f4f2f8`, `--pm-focus-gap: #08070c`.
   - Add `--pm-disabled-bg: #1e1b27`, `--pm-disabled-fg: #8a8698`, `--pm-disabled-edge: #2e2a3a`.
   - Add primary hover `#c287ff`→`#ff6de0`, primary pressed `#a35cf0`→`#ec45c8`.
   - Add secondary hover (bg `#1a1722`, edge 45%) and pressed (bg `#24212d`, edge 60%).
   - Rename `--pm-field-edge` to `--pm-input-edge` (v1 name). Update `--input`.
   - Board tokens: last-move hatch `rgb(240 212 140 / .62)` and `/ .28`, select fill `rgb(244 242 248 / .2)`, mark `rgb(8 7 12 / .5)`, check tint `rgb(190 90 80 / .32)`, check wedge `#a84a45`.
   - Remove the "Provisional" comment block. Cite the States section instead.
3. **States rules** in `globals.css`:
   - `:focus-visible`: 2px `--pm-focus` outline, 2px offset. On base the gap already is base.
   - `.field:focus-visible`: edge turns `--pm-focus` plus the 2px gap and 2px ring as box-shadow, as v1 card 5 shows.
   - `.btn-primary`, `.btn-secondary`: hover under `@media (hover: hover)`, pressed colours with `scale(0.98)`, colour changes instant.
   - Disabled: no opacity. `--pm-disabled-*` colours, `cursor: not-allowed`, no hover or press.
   - New `.notice-error` (1px `--pm-error` inset edge on surface, no fill), `.error-text` (`--pm-error`), `.field[aria-invalid="true"]` edge.
   - New `.pill` class from the report radio pills, with disabled tokens. F3b setup reuses it.
4. **Swap provisional uses**:
   - `web/app/report/report-client.tsx`: the radio pills use `.pill`. The error notice uses `.notice-error` instead of the 3px left bar.
   - `web/app/page.tsx`: the sign-in error notice uses `.notice-error`.
   - `web/app/guest-upload.tsx`: the `error` outcome text uses `.error-text`, if it renders in a styled notice. Check at build.
   - `web/app/account/*` underline links keep `opacity-50`. Account is not restyled in Phase F yet. Listed in Risks.
5. **Tests first for the board** in `web/app/session/board.test.tsx`:
   - Pieces: each occupied square has `data-piece` (FEN letter) and an `<img>` with `/pieces/wR.svg` style source. Replaces the two `textContent` asserts.
   - Picking e2 on the start position marks e3 and e4 `data-target="move"`. Others have none.
   - A capture target gets `data-target="capture"`. En passant counts as a capture.
   - No target marks when read-only or with nothing picked.
   - The king of the side to move in check gets `data-check`. Not in check: none.
   - Each square has `data-shade` light or dark. a1 is dark.
   - Coordinates: rank labels on the left file, file labels on the bottom rank, `aria-hidden`. Accessible names stay `"e2 white pawn"`.
6. **Board** in `web/app/session/board.tsx`:
   - Export `isDark(square)`. `leak-board.tsx` reuses it instead of its own formula.
   - Square buttons get `bg-board-light` or `bg-board-dark`, the piece `<img alt="">` (same as `LeakBoard`), `data-piece`, `data-shade`.
   - `targets`: from `chess.moves({ square: from, verbose: true })`. Capture when the move has the `c` or `e` flag.
   - Check: the king square of `chess.turn()` when `chess.inCheck()`.
   - CSS in `globals.css` under "Session board": hatch on `[data-last-move]`, frame on `[aria-pressed="true"]` (3px text inset plus 1px dark inner line), dot and ring on `[data-target]`, tint plus four corner wedges on `[data-check]`.
   - Square focus: box-shadow with base gap and white ring, raised with `z-index`, so it shows on light squares.
   - Read-only squares look normal: no disabled colours on the board.
   - Board corner radius 6. Promotion picker: `.pill` buttons in a row.
   - Remove the "Unstyled: C6b adds the look" line from the docstring.
7. **Play screen** (v1 screen 04):
   - `web/app/session/page.tsx`: `main` at max 430 px, 24 px margin, `min-h-dvh`, flex column.
   - `web/app/session/session-run.tsx` playing branch: header row with "Item N of M" in muted label type. Below it 8-style segment bar, one segment per item: done white, current 42%, rest 16%.
   - Segment bar is a small local `Segments({ total, done })` in `session-run.tsx`, `aria-hidden` (the text already says the position).
   - `web/app/session/item-player.tsx`: timer as a muted label. Status lines ("Analyzing", "Checking your move", "Finding a hint", "Opponent played") muted, centred under the board.
   - Hint text in a `.card`. Choices and Why: stacked `.btn-secondary` buttons. A wrong choice shows the disabled tokens.
   - Hint and Skip: a bottom row of two `.btn-secondary`. Engine error: `.notice-error` with "Search again" as `.btn-secondary`.
8. **Refutation** `web/app/session/refutation.tsx`: heading in Outfit title size, board with the hatched last move, moves as small chips, "Next move" secondary, "Try again" the one primary.
9. **Intro** (v1 screen 03) in the `session-run.tsx` intro branch: empty segment bar, "Today's session: N items" as the title, loading text muted, "Start"/"Continue" as `.btn-primary` pinned to the bottom. Engine failure uses `.notice-error` with "Try again" secondary.
10. **Concept card** `web/app/session/concept-card.tsx`: `.card` per card, eyebrow "New card", Outfit title, muted category, "Continue" primary.
11. **Screenshots**: `web/e2e/screenshots.spec.ts` adds "session at 390 px". Seed the guest record the way `guest-session.spec.ts` does. Save `session-intro.png`, `session-item.png` (a piece picked: frame, dots, ring). Move the seed helper to a shared `e2e/guest-seed.ts` only if both specs need the same function.
12. Local checks (see Done means). Then docs (see Docs).
13. Commit on `feat/design-session`. Push, open the PR named by branch, confirm CI is green, run /handoff before merge review.

## Files to create or change
- Change: `web/app/globals.css`, `web/app/session/board.tsx`, `web/app/session/board.test.tsx`, `web/app/report/leak-board.tsx`
- Change: `web/app/session/page.tsx`, `session-run.tsx`, `item-player.tsx`, `refutation.tsx`, `concept-card.tsx`
- Change: `web/app/report/report-client.tsx`, `web/app/page.tsx`, maybe `web/app/guest-upload.tsx`
- Change: `web/e2e/screenshots.spec.ts`. Maybe create `web/e2e/guest-seed.ts`.
- Change tests only where markup changes: `item-player.test.tsx`, `refutation.test.tsx`, `concept-card.test.tsx`, `session-client.test.tsx`.
- Docs: `docs/product/phase-f-decisions.md`, `docs/product/design-notes.md`, `docs/reference/glossary.md` if a new term appears.

## Tests (written first for chess logic)
- Board targets and check are chess logic. Step 5 tests come before step 6 code.
- Existing Vitest suites in `web/app/session/` and `web/app/report/` pass. Text and role queries stay valid, since copy and roles do not change.
- E2E: `session.spec.ts`, `guest-session.spec.ts`, `report-flow.spec.ts` unchanged and green in CI. `screenshots.spec.ts` gains the session test.

## Done means (each check has a command and its expected result)
- `cd web && npx vitest run app/session app/report app/horizon.test.tsx` → all pass.
- `npm run lint --silent`, `npm run typecheck --silent`, `npm run format:check --silent` in `web/` → clean.
- `grep -n "opacity: 0.5\|Provisional\|field-edge" web/app/globals.css` → no match.
- `grep -rn "opacity-50" web/app/report web/app/page.tsx` → no match.
- CI on the PR: web, e2e, docker, lint, secrets green. The screenshots artifact holds `session-intro.png` and `session-item.png`.
- Cowork review compares the two screenshots with v1 screens 03 and 04 and the board legend.

## Docs (what this change updates: docstrings, reference, how-to, ADR, README, glossary)
- `phase-f-decisions.md` F3 row: split into F3a and F3b with branches and scope, plus the F3a result.
- `design-notes.md`: one line on the States tokens now in code, and the board states left for later (premove, hint arrow).
- Docstrings: `Board`, `isDark`, `Segments`, the `globals.css` header.

## Decisions for Shrish (plain language: options, recommendation, why)
1. **Split F3 in two.** F3a board and play now, F3b end screen and setup next. Recommend yes: the full F3 is about 650 lines.
2. **Screen copy.** v1 says "Position 1 of 8" and "Find the move you missed." The app says "Item 1 of 5" and has no title. Recommend keeping app copy in F3a. E2E tests read it, and F3 is styling. A copy pass can follow with its own test updates.
3. **Legal dots on by default.** v1 account toggles show "Legal move dots" on. No setting exists yet. Recommend always on now. A toggle comes with the account screen.
4. **Mark the opponent's puzzle reply with the hatch.** Needs a new UCI field in the player reducer, which is behaviour. Recommend later, with the solved screen.
5. **End screen route count (for F3b).** v1 lights one route square per solved item, out of 8. Sessions have 5 or more items. Recommend lighting `round(8 × solved ÷ total)`, so a perfect session lights the whole route. Decide now so F3b can plan it.

## Risks and things out of scope
- Out of scope, listed for later: premove state, hint arrow, solved screen, swipe-up sheet, story swipes, × close, opponent-reply hatch, motion (F4), account page disabled links.
- Out of scope for F3a, planned for F3b: end screen, push prompt, `session-client.tsx` message screens, setup.
- Risk: `img` pieces inside 64 buttons may slow first paint on a phone. The 12 SVGs are tiny and cached. Check the CI screenshot only.
- Risk: the focus box-shadow on squares can clip under neighbours. `position: relative` plus `z-index` on focus fixes it. The screenshot spec does not cover focus, so Cowork checks it by keyboard on a local run.
- Risk: renaming `--pm-field-edge` misses a use. Grep for it before commit.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- None

## Review (Cowork, 2026-12-06)

Verdict: approved with 3 required changes. Build may start.

Checked against main at 218eb18. `--pm-field-edge` has 3 uses, all in `globals.css` (lines 54, 65, 126). `leak-board.tsx` line 35 has its own shade formula, so the `isDark` reuse is real. `opacity-50` remains in `account/delete-form.tsx` and `account/linked-accounts.tsx` (out of scope) and in `report/report-client.tsx` (in scope).

### Decisions (Shrish approves all as recommended)
1. Split F3 into F3a and F3b. Yes.
2. Keep app copy in F3a. Yes. A copy pass follows later with its own test updates.
3. Legal dots always on. Yes, until the account toggle exists.
4. Opponent-reply hatch later, with the solved screen. Yes.
5. F3b end screen lights `round(8 × solved ÷ total)` route squares. Yes. Zero solved lights none. A perfect session lights all 8.

### Required changes
1. **Focus in the screenshot spec.** Shrish has no easy local run, so Cowork cannot check focus by keyboard. Add `session-focus.png`: Tab onto a light square and a dark square in turn, or focus one of each programmatically with `:focus-visible` forced by keyboard. The ring must be visible on both shades and not clipped by neighbours.
2. **Accessible names stay unchanged.** Square names keep the form "e2 white pawn". Piece `<img>` gets `alt=""`. Add one test that asserts a square's name after the image swap.
3. **Check tint is display only.** It reads `chess.inCheck()` from the current FEN, including refutation steps. Add one test on a refutation step position in check, so the stepper shows it too.

### Notes (not blocking)
- Name the en passant test case after the `e` flag so the reason is clear.
- Segment bar: one segment per item, so widths vary with item count. Fine. Keep it `aria-hidden`.
- Disabled colours on a wrong choice must not drop text contrast below 4.5:1. `#8A8698` on `#1E1B27` passes.
- Account page links keep `opacity-50` until the account restyle. Record that in the F3 row.
- Commits carry Shrish's name only. Stage named paths only.
