# Design Approach: UI, UX and Motion

Research run on Oct 21, 2026. Scope: how Premove gets a professional, distinctive interface from AI design tools (Claude Design or Google Stitch) without the generic "AI slop" look. Shrish and Cowork revisit this before the design session starts.

## Why AI designs look generic
- A model fills every open design choice with the most common pattern in its training data.
- The results: purple-to-blue gradients, Inter as the display font, a centered hero, three equal feature cards with icons in circles, glass cards, gradient text.
- The fix is process, not a better one-shot prompt. Set the direction first, lock it in a design system, then generate screens.

## Workflow
1. Ground the design in the subject. Use the vocabulary of chess: scoresheets, clocks, notation, real positions from the user's own games. Take one aesthetic risk with a reason.
2. Use 1 or 2 references, not 10. State what to copy from each: spacing, type scale, color use. Many references average into a generic result.
3. Fix the design system before any screen: fonts, exact hex colors, spacing scale, radius by role, card treatment, motion rules. Keep it in a `DESIGN.md` (Google's open format) or a Claude Design design system.
4. Generate 2 or 3 distinct directions. Shrish picks one.
5. Give feedback with exact values ("24 px gap", "48 px headline, -2 % tracking"), not adjectives ("more premium").
6. Review every screen with the checklist below before it goes to code.

Real content is the strongest guard against generic design. Every report card shows a real position and real numbers. Designs never use placeholder text, fake names or invented statistics.

## Anti-slop checklist
- Typography: no Inter or Roboto as the display font. Body text at weight 400. A deliberate type scale. Negative tracking on large headlines. Lines of 60 to 75 characters.
- Color: no purple-to-blue gradients, gradient text or neon on dark. Tinted neutrals, not pure black or white. The brand color only on the primary action and the logo.
- Layout: not everything centered and carded. No identical card grids, no nested cards. Left-aligned, asymmetric compositions with a varied spacing rhythm.
- Components: radius differs by role. One depth treatment per card. Not every button is primary. No arrow chevron on every call to action.
- Content: no stock names, fake brands, round unsourced numbers, filler verbs (unlock, supercharge) or decorative emoji.
- States and accessibility: empty, loading, error and disabled states exist. Visible focus. Touch targets of 44 px or more. WCAG AA contrast. `prefers-reduced-motion` handled.

## Motion rules
- Each animation answers a question: something happened, something is loading, something is interactive. Otherwise remove it.
- UI animations stay under 300 ms. Exits are faster than entrances. Button feedback 100 to 160 ms. Dropdowns 150 to 250 ms.
- Ease-out by default, with custom curves such as `cubic-bezier(0.23, 1, 0.32, 1)`. No ease-in and no bounce on UI.
- Animate only `transform` and `opacity`. Enter from about `scale(0.95)`, never from 0.
- Frequent actions barely move. Rare moments (first report, a solved position) can delight.
- Reduced motion keeps fades and drops movement.
- Tools stay as decided in Phase B: CSS and Tailwind, React `<ViewTransition>`, Motion.

## Tools
| Tool | Use | Watch |
|---|---|---|
| Claude Design | Design system, 2 to 3 directions, inline comments, `/design-sync` and `/design` handoff to Claude Code | Token-heavy. Shares limits with chat and Claude Code. Work in focused sessions |
| Google Stitch (Gemini 3) | Up to 5 related screens, React export, DESIGN.md export. Free tier about 350 generations per month | Labs experiment. The Claude Code bridge is a third-party MCP proxy |
| Impeccable | Agent design vocabulary and a detector with 61 anti-pattern checks (critique, audit, polish) | Check the license before install |
| Vercel Web Interface Guidelines | `/web-interface-guidelines` review of UI code: accessibility, keyboard, forms, motion | Use before each UI PR |
| `@google/design.md` CLI | Lint a DESIGN.md, including WCAG contrast | Alpha |

## Research
- References, the Claude Design and Stitch split, and engagement psychology: `docs/product/design-research.md`.
- Brief, storyboard and starting directions: `docs/product/design-brief.md`.

## Where it fits
- Session C6b (design, before C7): see the session plan in `docs/product/phase-c-decisions.md`.
- C7 and C8 build to the chosen design. Each UI PR runs an anti-slop and guidelines review.
- Phase F: a polish pass before the first deploy (hero animation, transitions, final visuals).

## Sources
- Claude Design: https://support.claude.com/en/articles/14604416-get-started-with-claude-design
- Claude Design design systems: https://support.claude.com/en/articles/14604397-set-up-your-design-system-in-claude-design
- Claude Design overhaul: https://venturebeat.com/technology/anthropic-ships-major-claude-design-overhaul-with-design-system-imports-code-round-trips-and-a-fix-for-its-token-burning-problem
- Why AI design looks generic: https://www.superdesign.dev/blog/why-ai-design-looks-generic
- Purple gradient default: https://prg.sh/ramblings/Why-Your-AI-Keeps-Building-the-Same-Purple-Gradient-Website
- Impeccable anti-patterns: https://mintlify.wiki/pbakaus/impeccable/concepts/anti-patterns
- AI slop detection checklist: https://github.com/Laith0003/ux-skill/wiki/How-to-detect-AI-slop-in-your-design
- Animation rules (Emil Kowalski): https://www.ui-skills.com/skills/emilkowalski/emil-design-eng
- Vercel Web Interface Guidelines: https://vercel.com/changelog/web-interface-guidelines-now-available-as-an-agent-command
- DESIGN.md: https://themenonlab.blog/blog/google-design-md-ai-agents-design-systems
- Stitch: https://developers.googleblog.com/stitch-a-new-way-to-design-uis/
