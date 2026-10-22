# Design Research: References, Tools and Engagement Psychology

Research run on Oct 22, 2026, for the C6b design session. It extends `docs/product/design-approach.md` (method, anti-slop checklist, motion rules). Shrish and Cowork discuss it before C6b starts. Nothing here is decided yet.

## 1. Reference products

Study each product for one or two things, not its whole look. Section 5 of the method says to pick 1 or 2 references at the end.

### Chess
| Product | Study | Avoid |
|---|---|---|
| Lichess (lichess.org) | Speed, no ads, the board as the hero, Puzzle Storm (short timed bursts) | Crowded home screen with many ways to start a game (Pratt critique) |
| Chess.com Game Review | Why players love move labels and one accuracy number. The coach framing | Badges and banners everywhere |
| Aimchess | A report built from a user's own games. Our nearest competitor. Study it to differ from it | Dashboard of many equal charts |

### Learning and habit
| Product | Study |
|---|---|
| Brilliant (brilliant.org) | Learn by doing in small interactive steps. Calm, crafted illustration. One idea per screen |
| Duolingo | Instant feedback, end-of-lesson celebration, a character with personality. Read with our "Avoiding the Duolingo problem" rules |
| Headspace | A calm habit app. Warm color, rounded friendly type, no pressure |
| Typeform | One question per screen. A model for the 3 self-rating taps while games analyze |

### Data stories and sharing
| Product | Study |
|---|---|
| Spotify Wrapped | Data told as a story, one card at a time. An identity label the user recognizes. Built to share. The closest model for the instant report |
| Strava | Personal stats as a story, year summaries, social proof that feels earned |
| Wordle and NYT Games | One short daily ritual. A spoiler-free share grid. Low effort, real challenge |
| Monkeytype (monkeytype.com) | Minimal and fast. Clear stats right after a test. A community favorite. Close to our "result after a short task" moment |
| Apple Fitness rings, Oura | Progress shown as a ring that fills. One readiness number with its reasons |
| The Pudding (pudding.cool) | Visual data essays. How to make a chart feel like a story |

### Product craft
| Product | Study |
|---|---|
| Linear (linear.app) | Restraint, typography, speed, keyboard feel. Detail in small states |
| Things 3 | Calm task completion and a small reward on finish |
| Stripe Press (press.stripe.com) | Editorial typography. A model if Premove goes for a "chess book" feel |

Possible directions to compare in the session (examples, not choices):
- Editorial: a chess book or scoresheet feel, serif headlines, paper tones, ink accents.
- Calm coach: warm, soft, friendly, like Headspace or Brilliant.
- Sharp instrument: dark, precise, fast, like Linear or Monkeytype, with one strong accent.

## 2. Where designers find references
| Platform | Best for |
|---|---|
| Mobbin | Real mobile app screens and full flows (onboarding, results, settings) |
| Refero | Large library of real web and iOS screens, searchable by pattern |
| Page Flows | End-to-end journeys recorded as video (onboarding, upgrades) |
| Godly | Current, high-craft websites |
| Awwwards, CSS Design Awards | Award-level web design and motion. Often too heavy for a product |
| Land-book, Lapa Ninja, One Page Love, Landing Love | Landing pages. Landing Love records the scroll motion |
| Httpster | Unusual, experimental web design |
| Pinterest, Cosmos (cosmos.so), Savee, Are.na | Mood boards. Collect colors, type and texture beyond UI |
| Dribbble, Behance | Visual ideas and case studies. Many shots are concepts that never shipped |
| Fonts In Use, Typewolf | Real type pairings in use |
| Google Fonts, Fontshare | Free fonts with commercial use |

Workflow: save 10 to 20 screens you like on one board. Then remove until 4 to 6 remain. For each, write one line: what exactly you like.

## 3. Claude Design or Google Stitch

### What the comparisons say
| | Google Stitch | Claude Design |
|---|---|---|
| Cost | Free, about 350 generations a month | Part of a paid Claude plan. Uses the same limits as chat and Claude Code. Token-heavy |
| Strength | Fast exploration. Up to 5 linked screens. Clickable prototype. Many variants cheaply | More polished first output. Design system from our codebase (`/design-sync`). Inline comments. Handoff to Claude Code (`/design`) |
| Exports | DESIGN.md, Figma, HTML and CSS, React | HTML, PDF, PPTX, Claude Code handoff |
| Weak point | First output needs more refinement | Credit use on large projects |

A hands-on comparison on Substack found Claude Design more polished on the same prompt, and Stitch a usable but rougher start. Its workflow: explore in Stitch, polish and hand off in Claude Design. Other comparisons agree on the split.

### Recommended split for Premove
1. Explore in Stitch (free). Generate the 3 directions from the brief for 2 screens only: the landing page and one report card. Iterate freely. Export the chosen direction as DESIGN.md and screenshots.
2. Build in Claude Design. Import the DESIGN.md, the screenshots and our code (`/design-sync`). Build the design system, then the key mobile screens: landing, analyzing, the 5 report cards, the share card.
3. Hand off with `/design` to Claude Code in C7 and C8.

### Rules that save credits and give better output
- Write the brief once (Cowork prepares it). Paste it at the start of every new project.
- One screen at a time in Claude Design. Lock the design system before screens.
- Fix small things with direct edits, not model turns.
- Give feedback with exact values ("24 px gap", "headline 40 px").
- Run every screen through the anti-slop checklist before it goes to code.
- Note: the standalone claude.ai/design version closes on Dec 14, 2026. Design systems made there must move before then.

## 4. Engagement psychology for short attention spans

Our growth doc already uses if-then cues, tiny first steps, the peak-end rule, endowed progress, goal gradient, fresh starts, and it rejects fear-of-loss streaks and loot-box rewards. This section adds design-level ideas.

### Behavior: B = MAP (Fogg)
A behavior happens when motivation, ability and a prompt meet. Motivation rises and falls, so design for ability: fewer steps, fewer choices, less thinking. Match the prompt to the user: a reminder when they already want to act, friction removal when they want to but find it hard.
In Premove: one tap from the cue to a loaded position (already planned). The landing page asks for one thing only, the username.

### Attention and interruption
Mobile learners are interrupted often: notifications, people, travel, mind-wandering (Schneegass et al., mobile task resumption). Designs that help:
- Save state after every position, so an interrupted session resumes at the next position.
- On return, show a one-line memory cue: "You were on position 3 of 6: a hanging bishop."
- Keep every item short (30 to 90 seconds, already planned) and show "1 left" near the end. Unfinished tasks stay in mind (Zeigarnik effect), and motivation rises near a goal (goal-gradient effect).
- Make the session length a choice (5 or 10 minutes) and honor it exactly.

### Waiting: the analyzing screen
- Show the work. People value a result more when they see the effort behind it (the "labor illusion", Buell and Norton 2011). Show "Analyzing game 12 of 50" and real findings as they appear: "3 hanging pieces found so far".
- Use the wait. The 3 self-rating taps fill it, one question per screen (Hick's law: fewer choices, faster decisions).
- Keep each response under about 400 ms (Doherty threshold), so the app feels instant.

### The reveal: the report
- One card at a time, like Wrapped. Each card opens a question the next card answers (a curiosity gap).
- One number per card stands out (Von Restorff effect). Everything else stays quiet.
- An identity label on the style card can make the report personal ("You play best in closed positions"). It must rest on the data and show its sample, not a vague horoscope line (the Barnum effect).
- End on the biggest leak and a position the user solves (peak-end rule, and the first rep of training).

### Needs that keep people coming back (Self-Determination Theory)
- Competence: show real improvement in real games, not points.
- Autonomy: let users choose session length, skip an item, or see the answer. No guilt messages.
- Relatedness: the share card, and later friends who compare improvement.
- Research on "radiant patterns" proposes these three needs as the ethical base for engagement, against dark patterns that serve the app instead of the user.

### Polish matters
People judge attractive interfaces as easier to use (aesthetic-usability effect). A crafted first screen earns the trust that makes users type their username.

### Lines we do not cross
No fear-of-loss streaks, no fake urgency, no random reward boxes, no hidden opt-outs, no guilt notifications, no claims without data. These rules stay from the growth doc.

## 5. Chess sites: Shrish's review and user sentiment (Oct 22)

Shrish's notes (laptop):
- Lichess: puts the user straight on time controls. The home page is a little crowded. The knight logo drawn behind the time-control grid is a strong brand idea: a symbol with meaning that ties the page together.
- Chess.com: minimal home page, but the hero ("#1 site" line and an animated board) gives no direct action to start.
- Aimchess: login wall before any value, no Google sign-in, the Android app does not install on a current phone, and a logo with no link to chess.

Market and user sentiment:
- Chess.com is the mass-market leader: 250 million registered members (Feb 2026), 8.7 million daily active users in Q4 2025 (up 17.5 %), 15.6 million app installs that quarter. Growth came from streamers and humor (Nakamura, Botez, GothamChess), short clips on TikTok and Reddit, and the feeling that "you don't have to be good to play". No public age split was found.
- Chess.com Game Review is part of that pull. Its move labels, above all the rare "brilliant" (!!), feel earned and give a small story to each game. The home page hero shows the !! badge for this reason.
- Lichess wins with enthusiasts: no ads, everything free, open source, a clean game screen. Critics name a crowded home page and many ways to start a game by mistake.
- Aimchess: owned by Chess.com since the Play Magnus deal (Dec 2022). The apps have had no release since mid-2024, and a competitor's page calls it maintenance mode. App Store rating 3.9 from 196 ratings (reviews 2020 to 2023). Users like training from their own games, the Daily Plan, and no streak pressure. They dislike an unclear start ("a library, not a classroom"), bugs, an unpolished board, paywalled features, and the price.

Lessons for Premove:
- Value before sign-up. The instant report needs no account (already planned).
- One clear first action on the landing page: the username box.
- A small, earned reward moment like the !! label. In our report it is the biggest-leak reveal and the solved position.
- A logo and visual motifs that come from chess and from the name "Premove" (a move made before the opponent's turn).
- Keep Aimchess's good parts (own games, no streak pressure) and fix its weak ones (guided start, polish, a board that feels good).

Sources: Chess.com Q4 2025 board report via https://voxbooster.com/blog/online-chess-statistics-2026, https://www.michigandaily.com/statement/streaming-strategy-and-the-sudden-resurgence-of-chess/, https://www.chess.com/blog/bjbalas/science-of-chess-what-makes-a-move-seem-brilliant, https://siddhesh.substack.com/p/chesscom-vs-lichess, https://chessdock.com/learn/what-happened-to-aimchess (a competitor), https://www.raindropchess.com/aimchess-review-does-personalized-chess-training-actually-work/, https://apps.apple.com/us/app/aimchess-learn-chess-online/id1524941307

## 6. Direction from Shrish, and research behind it (Oct 22)

### What Shrish wants
- Landing page as one long scroll story. Chess pieces and short game clips animate inside the feature explanations and lead to the first step.
- Guidance at first, but subtle: exposition through the page, not a pop-up tutorial. After that, an open sandbox.
- Web is the main platform now. Benchmarks come from products where the website is the main surface, not from app-first products.
- Clear message: a visitor understands the core idea in the first screen. (Typeform's landing page failed this for him.)
- Cool and catchy for Gen Z. Break the "boring chess training" image. No serif fonts: they read as corporate or elite to him.
- Mascot: neutral for now.
- No sign-in before the basic product works.

### Research
- Try before sign-up works. Duolingo moved the sign-up screen behind a first lesson and saw about 20 % more daily active users. Brilliant's landing page lets visitors solve a problem in the hero. A landing-page teardown praises that and faults its vague hero copy ("learn by doing" names no subject).
- Spotify Wrapped: 2021 to 2023 are remembered as the fun, creative years (Audio Aura, listening personality, genre and city ideas, vivid color). 2024 was called flat and rushed: plain slides, blocky graphics, no personality feature, an AI podcast seen as impersonal. 2025 won fans back: vertical scroll, textured visuals, motion, quizzes, a listening-age hook, playful captions. Lessons: build a world, not a slideshow. Alternate intense and calm screens. Make the data interactive. One theme throughout. Craft is what makes people share.
- Mascots: Duo works because the owl is the brand's voice, funny on TikTok, and shared widely by Gen Z. It needs a committed personality and steady content. The same character also carries the "Duo guilt-trips you" image, which conflicts with our no-guilt rule.
- Gen Z interface notes: expressive, bold visuals with smooth motion, but clear hierarchy (one sources calls it "functional maximalism"). Text-heavy screens feel dated. Dark mode is widely preferred (one survey: 73 %). Treat these as trend pieces, not research.
- Scroll stories (The Pudding, responsive scrollytelling): plan for mobile first. Keep native scrolling: no scroll hijack, no steppers, no swipe-only navigation. Keep each section short. Avoid `vh` units for scroll triggers on mobile. Replace hover effects with visible labels on touch.

### Proposed for the design session
- Landing: a short scroll story of 4 to 6 sections. Each section shows one idea with a moving board (your blunder, the fix, the habit, the proof in real games). The username box stays reachable at all times (top and bottom, or sticky). The first screen states the idea in one line. Server-rendered headline first, motion after (Phase B rule). Reduced motion gives a still version.
- Guidance: each section's motion points to the next step. After the report, the visitor gets the full app without a tour.
- No account wall: the instant report and the first training session work without sign-in. Progress stays in the browser. Sign-in appears when there is something to save: the daily plan across devices, notifications, history. Phase D planning updates the journey.
- Type: modern sans-serif. Pick for character, not Inter (anti-slop checklist). Candidates come from Google Fonts or Fontshare in the session.
- Mascot: no character at launch. Give the brand a signature motif instead, taken from the name: a premove is a move queued before the opponent moves, so a ghost piece or a queued-move arrow can guide the eye through the landing scroll and the app. Revisit a character after real user feedback.

### Follow-up (Oct 22)
- Sections replace each other as the user scrolls. Each section owns the screen, then leaves completely.
- Transitions link the two sections with a shared object, not a generic fade or slide. Example: the checkmated king falls off the first board and lands on the board of the next section, or turns into the next element. Film calls this a match cut. Interfaces call it a shared-element transition.
- Build note: pinned sections (`position: sticky`) driven by native scroll, with scroll-linked motion (Motion `useScroll`, or CSS scroll-driven animations). The user keeps normal scrolling, so it is not scroll hijacking. React `<ViewTransition>` covers route changes. Reduced motion shows the end state of each section.
- Design tools give still screens. The transitions need a storyboard (one frame per beat) in the design session, and a prototype in code in C7.
- Black background: chosen direction. Use a near-black with a slight tint, not pure `#000`, and off-white text, not pure `#fff`. Pure black and white side by side cause glare and blur on OLED phones. Board colors and the accent need a contrast check on the dark background.
- Open: define the "sandbox" (what a visitor can do after the report). Later.
- Open: Shrish judges the premove motif when he sees it in the session.

Sources: https://taplytics.com/blog/duolingo-ab-test-onboarding, https://landingdoctors.com/teardowns/brilliant-org (a vendor), https://www.growthdives.com/p/2025-spotify-wrapped-the-best-year, https://www.idsnews.com/article/2024/12/column-spotify-wrapped-2024-disappointing, https://dailynews.co.za/technology/mobile-apps/2025-12-04-spotify-wrapped-2025-wins-fans-over-after-last-years-letdown, https://olsonzaltman.com/devilish-duo-why-brand-mascots-still-have-a-place/, https://www.aufaitux.com/blog/tactile-maximalism-gen-z-ui/, https://pudding.cool/process/responsive-scrollytelling/, https://growth.design/case-studies/duolingo-user-retention

## Sources
- Lichess design critique (Pratt): https://ixd.prattsi.org/2024/09/design-critique-lichess-ios-app/
- Spotify Wrapped (UX Collective): https://uxdesign.cc/why-is-spotify-wrapped-so-popular-5c503e79a3ee
- Psychology of Wordle (SNHU): https://www.snhu.edu/about-us/newsroom/hot-topics/psychology-of-wordle
- Design reference platforms: https://jsdevspace.substack.com/p/20-design-reference-platforms-beyond
- Claude Design vs Stitch, hands-on: https://engincanveske.substack.com/p/i-tried-both-claude-design-and-google
- Claude Design vs Stitch (Renda, a vendor): https://tryrenda.com/learn/claude-design-vs-stitch
- Claude Design vs Stitch (vibecoding.app): https://vibecoding.app/compare/claude-design-vs-google-stitch
- Laws of UX: https://lawsofux.com/
- Fogg Behavior Model: https://www.thebehavioralscientist.com/?p=3058
- Mobile task resumption (Schneegass et al., 2019): https://www.medien.ifi.lmu.de/pubdb/publications/pub/schneegassch2019MobileTaskResumption/schneegassch2019MobileTaskResumption.pdf
- Radiant patterns (SBC IHC 2022): https://sol.sbc.org.br/index.php/ihc_estendido/article/view/22067
- Labor illusion: Buell and Norton, "The Labor Illusion", Management Science, 2011
