# Roadmap

Order of work from design to launch. Time estimates assume part-time work alongside college and will need adjusting.

## Phase A: Validate before building (1-2 weeks, parallel with setup)
- Run a week of manual 10-minute sessions with 5-10 friends (BITS chess club): positions picked with Stockfish and Claude from their Lichess games.
- Measure: do they come back unprompted? Does the focus cue show up in their real games?
- 5-second name test for "Premove" with target users (later, see branding doc).

## Phase B: Foundations (1-2 weeks, done Oct 21)
- Monorepo: `web/` (Next.js), `api/` (FastAPI), `workers/`, shared generated client.
- Docker Compose for local dev; CI with lint, type checks, tests.
- Postgres schema v1: users, linked accounts, games, move analysis, items, attempts, skill mastery, plans, events.

## Phase C: MVP 1, the instant report (2-3 weeks)
- Landing page; Lichess username input; ndjson import.
- In-browser Stockfish analysis of the last 50 games.
- Feature tags (phase, structure, motifs), time-vs-criticality heuristic.
- Report cards: style, clock, you-think-vs-data, biggest leak with a solvable position, share card.
- This alone is a demo-able, resume-worthy product.
- Documentation system (Diátaxis, ADRs, docstrings, Vale). Session plan: docs/product/phase-c-decisions.md.

## Phase D: MVP 2, daily coaching (3-4 weeks)
- Lichess OAuth sign-in; setup (cue, length, weekly target); web push.
- Rule-based planner and session generator; hint ladder; "why not my move"; end-on-a-win; next-game focus.
- Browser import on open. Sessions built on open and prewarmed before the cue. Transfer check v1. Monday recap.
- Coach gateway: LLM gateway with claim check, cache and budget (docs/product/coach-and-scale-design.md).
- Position chat: free-text questions inside session items, answered on the board.
- Concept cards: `concepts` and `user_concepts` tables, the Collection tab.
- Focus check-in: `user_focus` table, weekly focus proposal.
- Capacity governor config and waitlist tables (off until needed).

## Phase E: ML track (7-8 weeks part-time, can overlap C/D, done Nov 22)
See ml-plan.md: theme classifier, think-time model, blunder-risk model, grounded coach evaluation.
- Starts right after Phase C and alternates with Phase D: about one ML session for every two product sessions. The ML results are the main portfolio piece for ML roles.
- Session plans: docs/product/phase-d-decisions.md and docs/product/phase-e-decisions.md (written Oct 22).

## Phase F: Launch (1-2 weeks)
- Hold (Dec 7): Phase F waits. Since Dec 14 the hold is lifted for design screens only, the D rows in `plans/design-queue.md`. Other Phase F work stays on hold. Since Dec 16 the design rows are on hold too. Work goes to the core product: the coach and detector G rows, then the H rows.
- Design polish pass before the first deploy: hero animation, page transitions, final visuals (docs/product/design-approach.md).
- Deploy to Cloudflare + Oracle free VM; backups; monitoring.
- Load test; security checks (authorization tests).
- Soft launch: friends -> BITS -> r/chess / Lichess forums.
- Track activation, D1/D7, North Star, Ellis survey after 2 weeks.
- Chess.com support with Google sign-in, before the soft launch (sessions CC1 to CC3 in `phase-f-decisions.md`).

## Phase G: Sandbox
- Starts with the E7 follow-ups, then the concept library, then the sandbox. See docs/product/coach-and-scale-design.md.
- Coach facts and position chat follow the verified fact graph design (plans/coach-verified-fact-graph-design-2026-12-09.md): G1, G2a to G2f, then G3a to G3d.

## Later
- Concept library + SEO pages; AdSense on SEO pages only.
- Opening trials; positional micro-lessons; tablebase endgame drills.
- Essential endgames as a finite "until" series: about 20 positions (Lucena, Philidor, opposition, rule of the square) with a visible finish line.
- Play it out: after a mistake, play the position on against a human-like opponent (Maia-2), not only see the answer. Noctie's main feature.
- Player model (knowledge tracing) once attempt data exists.
- Domain purchase and branding once the product works.
- Both sites on one account; freemium when the switch gate is met; mobile app.
