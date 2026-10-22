# Design Brief v0 (draft for C6b)

Draft by Cowork, Oct 22, 2026. Base for the C6b design session. It is preliminary: Shrish and Cowork add ideas as they find them. Method and rules: `docs/product/design-approach.md`. Research: `docs/product/design-research.md`.

## 1. The product in one line
Premove reads your last 50 Lichess games, finds the habit that loses you the most points, and trains it in 10 minutes a day. Progress is proven in your real games.

## 2. Audience and feel
- Players who want to improve but will not sit through lessons. Mostly young and online (Gen Z), Lichess players first.
- Feel: cool, energetic, a little bold. Chess training that does not look like homework. Confident, never smug.
- Not: corporate, elite, academic, childish, guilt-driven.
- Every claim rests on the user's own data and shows its sample.

## 3. Fixed choices
- Black base. Near-black with a slight tint (not `#000`), off-white text (not `#fff`). It is the site's natural dark mode.
- Modern sans-serif type with character. No serif. Not Inter as the display font.
- No mascot at launch. A premove motif (a ghost piece or a queued-move arrow) is tested as the guide. Shrish judges it in context.
- Web first, mobile-first layout. Benchmarks: products whose website is the main surface.
- No sign-in for the instant report and the first training session.
- Motion follows the rules in `design-approach.md` (transform and opacity, ease-out, reduced-motion version).

## 4. Screens in scope
1. Landing page: a scroll story of 5 sections plus a closing call to action (section 5 of this brief).
2. Analyzing screen: progress, live findings, the 3 self-rating questions, one per screen.
3. Report: 5 cards, shown one at a time.
   - Style (center types, critical share. Later maybe a "glimpses of" player comparison, see section 8).
   - Clock (rushed critical moves, slow flexible moves, blunders under 30 s).
   - You think vs your data (the 3 answers against the 4 area rates and play frequency).
   - Biggest leak, with a position from the user's games to solve on a board.
   - Share card (a PNG: username, games, the leak, its numbers).
4. Not yet: the sandbox (to define), training session screens (Phase D).

## 5. Landing scroll story (storyboard outline)
Each section owns the screen. The next section replaces it. A shared object carries over between sections (a match cut), not a fade or slide. The username box is reachable at all times.

| # | Message (one line, draft) | On screen | Transition to next |
|---|---|---|---|
| 1 | "Find the habit that loses you games. Free, in about a minute." Username box, "No sign-up." | A board mid-game. A ghost arrow queues a move before the opponent moves (the premove motif) | The queued move plays. It hangs a piece, which is captured and falls off the board |
| 2 | "Your games already know your weak spots." | The falling piece lands among other captured pieces. They stack into a count: "a free piece every 3 games" | The stack slides into a card frame |
| 3 | "We find your biggest leak." | A report card preview with one bold number and its sample line | The card turns over and becomes a board |
| 4 | "Fix it in 10 minutes a day." | A short puzzle from a real pattern, solved by an animated move | The solving move's arrow stretches into a week strip |
| 5 | "Then prove it in real games." | A week strip of real games: the leak count falls game by game | The last game ends in mate. The mated king falls into the closing section |
| End | "See your report." Username box again | The king lands next to the box | |

- Copy is draft. Every line gets a clarity check: can a new visitor say what Premove does after section 1?
- Reduced motion: each section shows its final frame.
- Performance: headline and box render first from the server. Motion loads after.

## 6. Design system: three starting directions on black
All three share the black base. Pick one in Stitch, then refine in Claude Design. Hex values are starting points. Every pair gets a WCAG AA check.

| Token | A: Night match | B: Arcade | C: Scoreboard |
|---|---|---|---|
| Idea | Sharp, fast, one hot accent. Pro-player energy | Playful and tactile. Sticker-like shapes, bold color | Tournament screen. Chess-clock numbers, bold condensed headlines |
| Background | `#0B0B0D` | `#0D0C10` | `#0A0B0B` |
| Surface | `#16161A` | `#1A1820` | `#141716` |
| Text | `#F1EFEA` | `#F4F1F7` | `#EEF1EE` |
| Muted text | `#9C9AA2` | `#A6A0B0` | `#98A19C` |
| Accent | Vermilion `#FF4D2E` | Electric yellow `#E9FF3D` with coral `#FF6B5B` | Signal amber `#FFB020` |
| Display type (candidates) | Clash Display or Cabinet Grotesk (Fontshare) | Bricolage Grotesque (Google Fonts) | Unbounded or Archivo Expanded (Google Fonts) |
| Body type (candidates) | Satoshi or General Sans (Fontshare) | General Sans | Archivo |
| Numbers | Tabular figures of the body font | Tabular figures | Tabular figures, large clock-style sizes |
| Corners | Small radius on cards, sharp buttons | Large radius, pill buttons | Square |
| Board | Dark slate and stone squares | Deep plum and sand squares | Charcoal and pale olive squares |

- Not allowed in any direction: purple-to-blue gradients, gradient text, glass cards everywhere, neon glow by default, emoji decoration.
- Fonts: confirm the license at pick time (Google Fonts are OFL, Fontshare fonts have their own free license).
- Piece set: confirm its license (some Lichess sets are non-commercial).

## 7. How to run the tools
1. Stitch (explore, free). Paste sections 1 to 3 of this brief and one direction from section 6. Ask for 2 screens: landing section 1 and the biggest-leak card, mobile. Repeat for A, B and C. Shrish picks one, or mixes with stated reasons.
2. Export the winner from Stitch as DESIGN.md and screenshots.
3. Claude Design (build). Import the DESIGN.md, the screenshots and the repo (`/design-sync`). Lock the design system first. Then one screen at a time: landing sections 1 to 5, analyzing, the 5 cards, the share card.
4. Storyboard the transitions in Claude Design as frames (start, middle, end of each match cut). C7 builds the motion in code.
5. Cowork reviews each screen with the anti-slop checklist. Feedback uses exact values.
6. Hand off to Claude Code with `/design` for C7 and C8.

Prompt frame for both tools:
```
You are designing Premove, a chess training web app. [Paste sections 1 to 3.]
Screen: [name]. Mobile first, 390 px wide. Direction: [A, B or C with its tokens].
Real content only: [paste real numbers from the golden report].
Avoid: serif fonts, Inter as display, purple gradients, gradient text, glass cards, identical card grids, emoji.
Give 2 variants.
```

## 8. Open items
- The sandbox: what a visitor does after the report.
- The premove motif: Shrish judges it in context.
- Player comparisons on the style card: "You show glimpses of Tal. There is still a long way to go. Let's travel it together." Rules: it rests on the user's tags and shows the sample. Name use: research below.

### Using real players' names (research, not legal advice)
- A Samsung Facebook app matched users with 3,000 Olympic athletes. 18 Olympians sued under California's right of publicity law. They said the app used their names next to Samsung ads, implying endorsement. That app is close to a "you play like X" feature on a share card.
- US right of publicity: use of a name for commercial advantage without consent. News, commentary and incidental mentions have defenses. A product feature is closer to commercial use.
- India: no single statute, but courts protect personality rights against unauthorized commercial use (Daler Mehndi 2010, Bachchan 2012 and 2022, Anil Kapoor 2023). The ASCI code bars misuse of a person's name in ads. News, parody and criticism are allowed.
- Chess.com licenses its named player bots, and Play Magnus was Carlsen's own company. Named personas in chess products are licensed.
- Lowest-risk path: style archetypes without names in the product and on share cards ("the attacker", "the grinder"). Next: historical champions in factual "glimpses of" phrasing inside the report only, not on share cards, after a legal check. Modern players' names only with a license.

## Sources
- Samsung Olympic Genome case: https://www.findlaw.com/legalblogs/tarnished-twenty/olympic-athletes-spitz-louganis-sue-samsung-over-genome-facebook-app/
- Right of publicity overview (EFF): https://ilt.eff.org/Right_of_Publicity.html
- Personality rights in India (Nyaaya): https://nyaaya.org/nyaaya-weekly/protecting-celebrity-identity-personality-rights-in-india/
- Play Magnus app: https://en.wikipedia.org/wiki/Play_Magnus_(mobile_app)
