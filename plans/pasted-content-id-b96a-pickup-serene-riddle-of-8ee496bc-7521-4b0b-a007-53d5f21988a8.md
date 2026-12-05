# F2: Landing, sign-in, report and guest upload to the design system

- Status: done (F2a). F2b plans again after F2a merges.
- Session: F2 (Phase F, `docs/product/phase-f-decisions.md` row F2)
- Task: Restyle the landing page, sign-in form, report page (both sites) and guest-upload states to the approved design system.
- Branch: `feat/design-landing-report` (F2a). `feat/design-report` (F2b) branches from main after F2a merges.
- Date: 2026-12-05

## Where we stopped (from HANDOFF.md)
- CC3 (Chess.com guest report) is done on `feat/chesscom-guest-report`. CI is green.
- **PR #137 is still OPEN** (`gh pr view 137`: state OPEN, not merged). F2 must branch from main after #137 merges. The build waits for that merge.
- No failing tests. Issues log has 4 CC3 lines.
- Next step: Cowork reviews #137, Shrish merges it, then F2 builds from this plan.

## Goal
- Replace the plain C7a screens with the approved Premove dark system: direction 2c with the 2a knight route (design export turn 3a, "Board horizon with knight route").
- Tokens live as CSS variables in `web/app/globals.css`, mapped into the Tailwind v4 `@theme`. The app is dark only.
- Fonts: Outfit 700 for display, Manrope 600 for labels and buttons, Manrope 400 for body at 15 to 16 px. Loaded with `next/font/google`, which ships with Next (no new dependency).
- Pieces: the 12 approved SVGs from `docs/design/chess-set/`. Board squares: Slate, light `#A3A0B2`, dark `#545069`.
- Rules from the token card: pieces and UI text are black and white only. Purple (`#B36BFF` to `#FF4FD8`) marks the chess element and one primary button per screen, nothing else. The horizon board appears on landing only in F2 and fades out before content. Text sits on plain `#08070C`.
- No behaviour change. Every `data-testid`, route, form action and message stays.

## Token sources and what needs the v1 export
Values below come from the token card in `Premove Visual System.dc.html` (turns 1 and 3) and `docs/design/chess-set/tokens.json`.

| Token | Value | Source |
|---|---|---|
| `--pm-base` | `#08070C` | token card |
| `--pm-surface` | `#121019` | token card |
| `--pm-text` | `#F4F2F8` | token card |
| `--pm-muted` | `#9C98AA` | token card |
| `--pm-accent-from` / `--pm-accent-to` | `#B36BFF` / `#FF4FD8` | token card |
| `--pm-board-light` / `--pm-board-dark` | `#A3A0B2` / `#545069` | tokens.json (Slate) |
| `--pm-last-move`, `--pm-legal-dot` | from tokens.json `states` | tokens.json |
| Fonts | Outfit 700, Manrope 600 and 400 | token card |

**Marked "needs v1 export"** (F2 uses the values seen in the export, written as provisional in a comment block in `globals.css`):
- Type scale. Seen: display 44 to 46 px/1.02, stat 24 to 28 px/1, title 17 to 21 px, body 16 px/1.55, label 11 to 14 px.
- Radius by role. Seen: 10 px input, 14 px card, 16 to 18 px panel, 32 px pill button.
- Spacing scale. Not on the card. F2 uses Tailwind's 4 px steps.
- Border and divider colour. Seen: `rgba(255,255,255,.08)`.
- Error colour, focus ring, disabled state, input style. Not on the card. F2 uses the check colour `oklch(0.62 0.1 25)` for errors, a 2 px `--pm-text` focus ring and 50% opacity for disabled. All provisional.
- Selected and capture square states ("see the design file"). Not needed in F2.

## Size estimate and split
Estimated source lines (SVG assets and tests excluded): about 750. Over 400, so two PRs, one after the other, never stacked.

- **F2a `feat/design-landing-report`** (about 330 lines): tokens, fonts, pieces, button classes, the horizon, landing, sign-in form, report links, guest-upload states.
- **F2b `feat/design-report`** (about 420 lines): the report page form, status, error and saved states, and the report as cards with a static board for the leak position. Replaces the raw JSON `<pre>`. Planned again with /pickup after F2a merges, from this section.

## Steps (in order, with file paths). F2a only
1. Confirm `gh pr view 137 --json state` shows MERGED. Then `git checkout main && git pull && git checkout -b feat/design-landing-report`.
2. Copy the 12 SVGs from `docs/design/chess-set/` to `web/public/pieces/` (`wK.svg` to `bP.svg`). Served as static files, so no bundler change.
3. `web/app/globals.css`: add the `--pm-*` variables to `:root`. Point the shadcn variables (`--background`, `--foreground`, `--card`, `--muted-foreground`, `--border`, `--ring`, `--destructive`, `--radius`) at them. Delete the `.dark` block and the unused sidebar and chart variables. Add `--font-display` and `--color-board-light/dark` to `@theme inline`. Add the provisional comment block.
4. `globals.css` component layer: `.btn-primary` (accent gradient fill, base-colour text, 32 px pill radius, Manrope 600), `.btn-secondary` (surface fill, text colour, 1 px border), `.field` (input), `.link` (underlined text). Plain CSS classes, no new component library.
5. `web/app/layout.tsx`: swap Geist for `Outfit({weight:"700"})` and `Manrope({weight:["400","600"]})` from `next/font/google`, as `--font-display` and `--font-sans`. Set `color-scheme: dark` and `<meta name="theme-color" content="#08070C">` through `viewport`.
6. New `web/app/horizon.tsx`: a server component. An 8x8 Slate board drawn in CSS grid, tilted with `perspective` and `rotateX`, faded to `--pm-base` with a mask. Purple marks the 8 route squares b1, c3, e4, g5, h7, f8, d7, b6 with a thin path. `aria-hidden`. F2 draws the final frame only. The trace-once animation goes to F4 (motion session).
7. `web/app/page.tsx`: hero with the horizon on top, `Premove` wordmark, Outfit headline, muted subline, 18+ line. Signed out: the primary button is "Get your free report" (to `/report?site=lichess`). `ReportLinks` keeps the Chess.com link as a text link. Signed in: "Today's session" is the primary button. Collection, Settings, Account and Sign out become secondary links. The 4 sign-in notices become styled notices with their test ids.
8. `web/app/sign-in.tsx`: styled checkbox row, hint and Privacy link. Both sign-in buttons use `.btn-secondary`, since the landing already has its primary. Disabled state at 50%. Markup, names and `formAction` stay.
9. `web/app/report-links.tsx`: text and links restyled. `NOT_AFFILIATED` stays as muted small text.
10. `web/app/guest-upload.tsx`: the status line becomes a surface notice. `done` gets a plain tick line. `refused`, `waiting` and `error` use muted text. No purple. Test id stays.
11. Update unit tests that query by role or text if labels move (`page.test.tsx`, `sign-in.test.tsx`, `report-links.test.tsx`, `guest-upload.test.tsx`). Add `horizon.test.tsx`: renders 64 squares, 8 route squares, `aria-hidden`.
12. Run the checks in "Done means". Run the anti-slop checklist and the web interface guidelines review on the diff. Record results in the PR body.
13. Push `feat/design-landing-report`, open the PR, confirm CI is green, run /handoff.

## Files to create or change (F2a)
- Create: `web/public/pieces/{w,b}{K,Q,R,B,N,P}.svg` (12 copies), `web/app/horizon.tsx`, `web/app/horizon.test.tsx`.
- Change: `web/app/globals.css`, `web/app/layout.tsx`, `web/app/page.tsx`, `web/app/sign-in.tsx`, `web/app/report-links.tsx`, `web/app/guest-upload.tsx`, and their tests if labels move.
- Not changed in F2a: `web/app/report/*` (F2b), `web/app/session/*` (F3).

## Tests (written first for chess logic)
- No chess logic in F2a. The horizon route is a fixed list of 8 squares. `horizon.test.tsx` checks each step is a legal knight move, so a typo fails.
- Existing vitest for the four changed components must pass unchanged in meaning.
- E2E specs that cover these screens must pass in CI: `sign-in.spec.ts`, `guest-upload.spec.ts`, `chesscom-guest.spec.ts`, `account.spec.ts`, `report-flow.spec.ts`.

## Done means (each check has a command and its expected result)
- `cd web && npm run lint` exits 0.
- `cd web && npm run typecheck` exits 0.
- `cd web && npm test -- --run app/` all pass.
- `cd web && npm run format:check` exits 0.
- `grep -rn "B36BFF\|FF4FD8" web/app` hits only `globals.css`. Purple comes only through the tokens.
- `grep -c "btn-primary" web/app/page.tsx` shows one per state (signed out, signed in).
- CI on the PR: web, e2e, lint and secrets green.
- Manual check on Shrish's phone over Wi-Fi: landing signed out and signed in, at 390 px, text contrast readable, reduced motion has nothing to stop.

## Docs (what this change updates)
- `docs/design/chess-set/README.md`: "Next" line says F2a copied the pieces to `web/public/pieces/`.
- `docs/product/phase-f-decisions.md`: F2 row says F2a and F2b.
- `web/app/globals.css` comment block lists the provisional tokens that wait for the v1 export.
- Glossary: add "Horizon: the tilted board behind the landing hero."

## Decisions for Shrish (plain language: options, recommendation, why)
1. **Split.** One PR over 400 lines, or F2a (landing and sign-in) then F2b (report). Recommend the split. The report needs new card markup and a board, which is half the work.
2. **Landing primary button.** "Get your free report" (to the report page) or "Sign in with Lichess". Recommend the report. The design hero leads to the username box, and the report needs no sign-in. Sign-in buttons become secondary.
3. **Dark only.** Recommend dark only. The approved system has no light variant. A light theme would need its own design pass.
4. **Horizon motion.** Draw the final frame now and add the trace-once motion in F4, or animate in F2. Recommend F4, which owns motion and reduced-motion rules.
5. **Hero copy.** The design says "Stop hanging pieces." That claim fits only users whose biggest leak is hanging pieces. Recommend keeping the current line "Ten minutes of chess training a day, built from your games." in the new type.
6. **F2b report test hook (decide before F2b).** E2E compares `report-json` across a reload. Recommend replacing it with a `report-summary` test id on the rendered cards and dropping the raw JSON from the page.

## Risks and things out of scope
- Risk: PR #137 is not merged yet. The build cannot start until it is.
- Risk: provisional values (type scale, radius, error colour) may change when the v1 export lands. They sit in one comment block, so a later change is small.
- Risk: the accent gradient on a button looks close to the "purple gradient" ban in `design-approach.md`. The approved token card allows it on one primary button only. The anti-slop review checks that it appears nowhere else.
- Risk: font files add about 60 KB. `next/font` self-hosts and subsets them, so no third-party request.
- Out of scope: the session board and its states (F3), the knight ring loader and all motion (F4), the end screen, setup and account pages, the privacy page layout.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- None. Outfit and Manrope come through `next/font/google`, part of Next. Both fonts are OFL. The piece SVGs are project assets drawn for Premove.

## Review (Cowork, 2026-12-05)

Verdict: approved. No required changes. Build F2a after #137 merges.

### Decisions
- 1: split into F2a and F2b. Agreed.
- 2: "Get your free report" as the landing primary. Agreed.
- 3: dark only. Agreed.
- 4: horizon motion in F4. Agreed.
- 5: keep "Ten minutes of chess training a day, built from your games." Agreed. Good catch: the design headline only fits one leak.
- 6: `report-summary` test id in F2b. Agreed.

### Notes, not blocking
- Replace the manual phone check with Playwright screenshots at 390 px (signed out and signed in), attached to the PR as CI artifacts. Shrish has no simple local run yet. The manual phone check joins the F11 go-live test.
- The v1 export: Cowork exports "Premove Design System v1" before F2b. F2a ships with the provisional block as planned.
- `next/font/google` downloads the fonts at build time. CI and the VM build need network to Google Fonts. Note it in the F8 deploy row so a firewalled build does not fail silently.
- Keep the purple grep check in CI, not only in Done means, if it is one line in the web lint job. Otherwise leave it to review.
- Update (Cowork, same day): the v1 export is done. `docs/design/claude-design-2026-12-05/Premove Chess Training System 02799a7d-5d47/project/Premove Design System v1.dc.html` holds the consolidated token card and screens, with the template copy fixed. Read its token card at build time and replace provisional values that it defines. Keep the provisional block only for values it does not define. The folder is git-ignored locally (.git/info/exclude).
