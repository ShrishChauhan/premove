# Premove (working name): Design Notes (v0.3, Oct 2026)

Working notes behind the Excalidraw diagrams in `/diagrams`. Sections are in the order decisions were made; later sections override earlier ones where they conflict. Not the final spec.

## Positioning
- Target user: wants to improve, will not sit through lectures or long study.
- Competitors (Chessiro, D4 Chess Club, Sensei, Aimchess, Chess.com Game Review) compete on explanations. We compete on habit, low effort, and proof that training transfers to real games.
- Plan: web platform (PWA) first, real users, then a mobile app on the same API.

## 1. User journey
1. Discover: Reddit, Lichess forums, college chess clubs, friends' shared profile cards.
2. Instant report, no signup: enter Lichess username (Chess.com in phase 2), games stream in with a progress bar, 3-question self-rating, optional 5 quick calibration positions (replaces the earlier 2-minute bot game). First session happens right after signup.
3. Aha moment: style (open vs closed, sharp vs quiet), time profile (slow on obvious moves, rushed on critical ones), perception gap (what you think vs your data), the one leak costing the most points, shareable card.
4. Commit: sign up only after value is seen, if-then cue ("After X, I do my session"), 5 or 10 minutes, weekly target instead of a fragile streak.
5. Week 1: one visible win by day 7 (e.g. fewer hung pieces).
6. Weeks 2-8 (habit window, Lally 2010 median 66 days): hidden 1-2 week focus blocks, Monday recap, "you used it" moments, opening trials when evidence is strong.
7. Lapse and return: missed days cost nothing, comeback on Monday or 1st of month, hook from a real game event, short re-entry session.
8. Month 2+: monthly before/after report, Pro tier, friends leagues later.
- North Star: weekly learning-active users (practiced AND played a real game).
- Inspiration: Duolingo (try before signup), Spotify Wrapped (share card), Headspace (personalized onboarding), Strava (real activity as source of truth).

## 2. Daily session (~10 min)
- Entry: one tap from cue, session precomputed overnight, first position already loaded.
- Warm-up (1-2 min): position from the user's last real game.
- Core (5-6 min, 4-6 items): timed decision positions, "which move is the blunder", "anything here?" (sometimes nothing), one new idea in a block then mixed review, difficulty tuned to ~85% success (Wilson et al. 2019).
- Story beat (1-2 min): master game moment in the same pawn structure, guess the next moves.
- Close (30 s): end on a solvable win (peak-end), one line of real progress, focus for the next real game (implementation intention).
- Branches: hint ladder on wrong answers; "why not my move" plays the engine refutation step by step; fast move on a critical position: if correct, user states the line and the engine checks it (right line = credit, wrong line = lucky); if wrong, penalize directly.
- Every attempt logged: item, skills, correct, time, hints.

## 3. Hidden plan loop
- Inputs: real games, session attempts, user input (self-rating, "what I saw", opening comfort).
- Game analysis: eval of each user move, phase, pawn structure, missed motif tags, time vs criticality, ECO.
  - Obvious move: large gap between best and second-best move. Critical move: several close candidates, or a single only-move.
- Player model: ~30 skills, each with mastery + uncertainty (Elo/IRT style, like Duolingo Birdbrain), style by structure, time profile, points lost per leak.
- Planner (hidden): focus = points lost x improvability x low mastery; 1-2 week blocks; spaced review.
- Session generator (overnight): items at ~85% predicted success from the item bank (own mistakes, 6.1M CC0 Lichess puzzles, "nothing here" items, master game fragments).
- Fast loop: every session updates mastery. Slow loop: weekly transfer check on real games. High drill scores + low transfer = change the format.
- Opening trial: only with strong evidence; 2-3 openings, tactics from them, 5-10 real games, judged on results, accuracy, comfort.
- Guardrails: minimum evidence before claims, general training while data is thin, every explanation engine-checked, plan hidden but progress visible.

## 4. Architecture
Principles (mapped to the FreeCodeCamp system design concepts):
- Push compute to the client: Stockfish WASM and Maia-2 (ONNX Runtime Web) run in the browser, so interactive analysis costs nothing per user and scales with users.
- Stateless API servers behind a load balancer; scale horizontally.
- Modular monolith first (FastAPI: auth, import, profile, planner, sessions, coach). Split a module out only when it needs separate scaling. No microservices or Kafka at the start.
- Async everything heavy: job queue (Redis first, managed queue later) + workers that autoscale on queue depth; onboarding jobs get priority; jobs idempotent (job id = game id).
- Caching layers: CDN (static app, item bank), Redis (sessions, rate limits, tomorrow's precomputed session), eval cache keyed by position hash seeded from the Lichess eval DB (416M positions, CC0), LLM explanation cache keyed by (position, move).
- Data: Postgres primary (users, games, move analysis, attempts, skills, plans), read replicas, partition attempts/moves by month later; object storage for raw PGNs; analytics events to a warehouse; feature flags + A/B testing; error tracking.
- LLM coach gateway: engine facts -> small LLM verbalizes -> claim check -> cache; per-user budget; template fallback if the LLM is down.
- Provider limits: Lichess export streams ndjson (~25-60 games/s depending on auth); Chess.com allows unlimited serial requests but parallel ones may get 429, so one shared per-provider limiter plus ETag/If-Modified-Since and incremental sync. Chess.com asks apps that access user data or are commercial to contact them, so plan for that before monetizing.

Scaling path:
- Stage 0 (0-1k): 1 API + 1 worker, managed Postgres + Redis, tens of dollars/month.
- Stage 1 (1k-50k): 2+ API servers, autoscaled workers, read replica, CDN, caches, A/B tests.
- Stage 2 (50k+): partition big tables, warehouse, split analysis + coach services, client-assisted analysis (browser analyzes its own games, like Lichess fishnet), Chess.com partnership.

Capacity math (estimates, benchmark before trusting):
- Instant report: 50 games, ~1,300 uncached moves x 10 ms = ~13 CPU-s (a few seconds on 4 cores).
- Deep profile: 200 games, ~5,000 uncached moves x 80 ms = ~7 CPU-min per new user. 1,000 signups/day = ~5 vCPUs busy.
- Daily sync: ~3 games/user; 100k daily users = ~10 vCPUs.
- LLM: ~5 calls/session x (1,500 in + 200 out tokens) on Haiku 5.5 ($0.10 / $0.50 per M) = ~$0.001/session.

Failure modes: traffic spike (CDN + queue absorb, report shows progress), provider down or 429 (backoff, cached games), LLM down (template explanation), worker crash (idempotent retries), bad deploy (flags, rollback).

## v0.2 decisions (Oct 18)

### Lichess first
- Phase 1 imports Lichess only. Lichess ToS allows personal or commercial use of its services, including the API, subject to rate limits; its databases are CC0. Chess.com (serial-only API, commercial/user-data apps must contact them) moves to phase 2.
- Trade-off: many casual Indian players are on Chess.com, so the early audience is smaller. Optional PGN upload can cover Chess.com users until phase 2.
- Dec 5, 2026: Chess.com joins before the soft launch, with Google sign-in. See `chesscom-design.md`.

### Measurement system (diagram 5)
- User-facing pyramid. Process (every session): sessions done, blunder check used in real games, focus cue applied, calculation claims verified. Performance (weekly, real games): blunders per game, blunders under time pressure, winning positions converted, time use score, accuracy in focus structure. Outcome (monthly): rating, 30-game rolling.
- Rationale: 2024 sport goal-setting meta-analysis (27 studies): process goals d = 1.36, performance d = 0.44, outcome d = 0.09. Burgoyne et al. 2019 reanalysis: serious study + play is the strongest predictor of chess rating (beta .62), instruction alone smaller (.19).
- Week-1 visible win: free pieces given away per game (fast to change at club level, measurable in 5-10 games).
- Time pressure metric supported by a 68M-game Lichess analysis: blunders climb as the clock runs down.
- When users see progress: in session (right/wrong only), after a real game ("you used it", only when true), Monday recap (1 process + 1 performance metric, only if change beats noise, min 5 games), milestones (threshold held 10 games), monthly (before/after positions + rating).
- Team-facing: North Star = weekly learning-active users; activation = report + first session within 24h; D1/D7/D30 cohorts and week-over-week returning users (Duolingo CURR idea); Sean Ellis test (40%+ very disappointed); transfer rate.
- Benchmark reference: consumer social M6 retention good ~25%, great ~45% (Lenny Rachitsky).

### Monetization roadmap (diagram 6)
- Phase 0: build and test with friends/campus, no monetization.
- Phase 1: free + AdSense, but ads only on public SEO content pages (opening guides, master game pages, theme pages), never inside sessions or the report. Reasons: Pandora 21-month experiment (each extra ad/hour cut listening ~2%, active days ~1.9%, effect kept growing for a year); ~25% of Indian traffic blocks ads (eyeo 2026); Lichess is ad-free; AdSense prohibits ads on navigation/behavioral screens and low-content screens. Revenue will be small: Indian education RPM estimated at roughly Rs 165-415 per 1,000 pageviews.
- Switch gate (suggested): WLAU 2,000+, week-4 retention curve flattening, Ellis test 40%+.
- Phase 2: freemium with a 14-21 day reverse trial (full Pro, then free). Freemium median trial-to-paid 2.1% vs hard paywall 10.7%, with similar 1-year retention (RevenueCat 2026); top freemium ~5% (Elena Verna).
- Free forever: one daily session, instant report, weekly recap, in-browser "why not my move". Never gate the habit.
- Pro: unlimited extra sessions, deep LLM coach chat, opening lab and trials, full deep reviews, monthly report, no ads.
- Pricing principles: regional pricing, monthly + annual discount, founding-member price, student plan, upgrade prompts at value moments, one-click cancel. Decoy pricing (Economist experiment) exists but use carefully.

## Tech stack (proposed Oct 18)
- Frontend: TypeScript + Next.js (React, App Router). SSG/ISR for SEO content pages, client components for the board and sessions. Tailwind + shadcn/ui. chess.js for rules, react-chessboard (MIT) for the board; avoid chessground unless open-sourcing (GPL-3.0).
- In-browser engines: Stockfish WASM in a Web Worker (GPL-3.0: ship as a separate file and link its source), Maia-2 via ONNX Runtime Web (check license).
- Backend: Python + FastAPI + Pydantic, SQLAlchemy + Alembic. Workers: Python (Celery or arq) on Redis. python-chess + native Stockfish for batch analysis.
- Data: PostgreSQL, Redis, S3-compatible object storage.
- Auth: Lichess OAuth as sign-in (proves account ownership) + email magic link.
- Ops: Docker from day one, GitHub Actions CI, pytest + Playwright, Sentry, PostHog. Typed API client generated from FastAPI's OpenAPI schema.
- Hosting: start on a PaaS (backend) + managed Postgres; Next.js on a plan that allows commercial use once ads go live; move to AWS when scale needs it.
- Mobile later: React Native (Expo) on the same API.

## License and cost audit (Oct 18)
Licenses (not legal advice):
- Permissive, no obligations beyond keeping notices: TypeScript (Apache-2.0), Python (PSF), Next.js, React, Tailwind, shadcn/ui, FastAPI, Pydantic, SQLAlchemy, Alembic, arq, ONNX Runtime (MIT), chess.js (BSD-2), react-chessboard (MIT), Celery (BSD-3), PostgreSQL (PostgreSQL License), Playwright (Apache-2.0), pytest (MIT), Docker Engine (Apache-2.0). Maia-2 code is MIT; weights license not stated, confirm before shipping.
- GPL-3.0: python-chess and Stockfish (incl. lichess-org/stockfish-web). Server-side use is not distribution, so no obligation to open the backend. Shipping Stockfish WASM to browsers is distribution: keep it a separate worker file, include the license, link the exact source. A future mobile app bundling Stockfish or python-chess needs a GPL plan.
- Avoid copying AGPL/GPL UI code: Lichess lila (AGPL), chessground (GPL). Check piece-set image licenses (some Lichess sets are non-commercial).
- Redis 8 is tri-licensed (AGPLv3/RSALv2/SSPL); running it unmodified for our own app is fine. Valkey (BSD) avoids the question.
- Lichess databases CC0; Lichess ToS allows commercial use within rate limits. Do not use Lichess branding to imply affiliation.

Cost traps and fixes:
- Vercel Hobby is non-commercial (ads need Pro, $20/seat + usage; overage bandwidth ~$0.15/GB; spend alerts do not stop billing unless a hard limit is set). Stockfish NNUE files are tens of MB per new user, so serving them from Vercel bandwidth adds up. Fix: Cloudflare (Workers paid $5/mo, static assets free, no egress fees) or keep Vercel and serve engine files from R2.
- Pay-per-command Redis (Upstash PAYG $0.20/100k commands) + polling job queues = bills even when idle. Fix: fixed-size Valkey/Redis container or a fixed plan.
- Supabase free pauses after 7 days idle; Pro is $25/mo with spend cap. Neon free scales to zero, but paid compute is per CU-hour (~$0.106), so an always-awake DB (workers polling) costs ~$77/mo per 1 CU; size small or pick Supabase Pro.
- Railway bills usage with no hard stop by default; set usage limits.
- PostHog free 1M events/mo; track only key events, cap replays. Sentry free: 5k errors, 1 user.
- Email: Resend free 3k/mo, $20 for 50k; SES ~$0.10 per 1k at volume. Prefer web push (free).
- R2: 10 GB free, $0.015/GB-month, free egress.
- LLM: hard monthly cap + per-user budget + explanation cache.
- Docker Desktop free for orgs under 250 employees and under $10M revenue. GitHub Actions free for public repos.

## AI-assisted coding risk controls (Oct 18)
Evidence: Veracode 2025 (LLM code insecure ~45% of the time; XSS 86%, log injection 88%; newer models not more secure), GitClear (duplicated blocks ~8x in 2024, less refactoring), Lovable CVE-2025-48757 (170+ apps exposed via missing Supabase RLS and client-side DB access), Replit agent deleted a production DB during a code freeze (2025), METR RCT (experienced devs 19% slower with AI while expecting a 24% speedup).
Controls:
- Architecture: no client-side database access; every read/write goes through FastAPI with auth checks. Design docs and module boundaries first; typed contracts (Pydantic, TypeScript, generated OpenAPI client).
- Security: per-endpoint authorization tests (user A cannot read user B), React escaping only (no raw HTML from LLM output), rate limits, secrets in env vars, Dependabot + secret scanning + CodeQL (free for public repos), ruff/bandit/eslint.
- Data safety: separate dev and prod databases; AI tools never get prod credentials; nightly backups to R2 and a restore drill; Alembic migrations reviewed by hand.
- Quality: CI must pass lint, type checks (mypy, tsc), unit tests for chess logic, Playwright e2e on key flows; small PRs; Shrish reads and can explain every merged change.
- Scale: load test (k6 or Locust) before launch, indexes and query review, queue + idempotent jobs, monitoring and alerts.

## Near-zero cost plan for the first months
- Frontend + SEO pages: Cloudflare free (static assets unlimited, 100k Worker requests/day, commercial use not restricted). Upgrade to $5/mo near the cap.
- Engine files, backups: R2 free tier (10 GB, free egress).
- API, workers, Postgres, Valkey: one Oracle Always Free ARM VM (2 OCPU / 12 GB since June 2026) with Docker Compose. Risk: Oracle cut limits without notice in 2026, so keep backups and keep it portable to a ~$5 VPS.
- Monitoring/analytics: Sentry free, PostHog free (1M events). Email: Resend free (3k/mo) + web push.
- LLM: template explanations from engine facts at first; small LLM later at ~$0.001/session.
- CI: GitHub public repo. Lichess API free.
- Only unavoidable cost: a domain (needed for AdSense, which also requires the applicant to be 18+ and to own the site).

## Capacity governor and waitlist (Oct 18, diagram 7)
Principle: run free; pay only when demand is proven. If demand never comes, it stays a zero-cost portfolio project.
- Free-tier binding constraints (estimates, measure in production): onboarding deep profiles on the free 2-OCPU VM (~7 CPU-min each at 200 games, so ~200/day with headroom, ~400/day at 100 games); PostHog 1M events/month (keep ~8 events/session); Resend 3k emails/month (push first). Daily sync, DB and Cloudflare are not the limit early on. Starting seat cap: ~500 active coaching seats, tune from real numbers.
- Never gated: instant report computed in the browser (Stockfish WASM), SEO pages, ads.
- Modes: Open (<70% seats), Batched (70-90%: profiles ready next morning using night CPU), Waitlist (>90%: new coaching seats queued), Expand (after spend gate).
- Cheap savings before any waitlist: overnight batching, 100-game profiles, client-assisted analysis, analytics sampling, dormant seats (inactive 21+ days keep data, release seat, reactivate with priority).
- Waitlist mechanics: join after the free report; 2 short questions + Lichess activity check give a priority score; referral bump (Robinhood style) with a cap; each active user gets 3 skip-the-line invites; Monday batch releases sized to freed seats; invites expire after 7 days; give value while waiting (report, small browser-generated position set); honest copy. Keep waits under ~30 days (about 50% convert within a month vs under 20% after 90 days).
- Spend gate (all must hold): projected wait > 30 days with 200+ waiting; current cohort week-4 retention healthy (target ~25%+, my threshold); invite acceptance 40%+; monthly spend <= ad revenue + a fixed personal cap.
- Expand: smallest step first (cheap analysis worker VPS, Cloudflare $5 plan), drain waitlist ~25% per week, stop if retention or system health drops.
- Implementation: capacity_config (seat_cap, daily_onboarding_slots, mode), waitlist_entries (priority_score, referral_code, referred_by, invites_left, status, invited_at), weekly invite job, mode switch as config/feature flag (no deploy), small admin page.

## Positional ideas and endgames in the curriculum (Oct 18)
- Yes, they are taught, but as just-in-time micro-lessons inside sessions, not titled courses. Rationale: chess skill rests on recognizing position types (chunks/templates, Gobet & Simon; masters hold ~50,000+ chunks), worked examples help novices and should fade with expertise (expertise reversal, Kalyuga/Sweller).
- Positional concepts: detected deterministically with python-chess feature tags (material signature: bishop pair, exchange, opposite-colored bishops; pawn structures: IQP, hanging pawns, Carlsbad, closed center; bad bishop; outposts; space). Triggered when mistakes cluster around a feature or it recurs in the user's games. Micro-lesson (~90 s): spot it in your own position, one principle + master-game worked example of the plan, 2-3 plan-choice positions verified by engine, spaced review, transfer check. Guidance fades over exposures.
- Endgames: (a) theoretical must-knows taught proactively by rating band (K+Q/K+R mates, opposition and key squares, Lucena, Philidor, opposite-colored bishop draws, wrong bishop + rook pawn), played out against a perfect defender using the free Lichess 7-piece tablebase; (b) practical conversion trained from the user's own endgames when the conversion metric is low. Priority set by points lost (endgame theory low priority below ~1500 except basics).
- Concept library: every concept the user has met becomes a revisitable card ("12 ideas learned"); the same concepts become public SEO pages. ~40-60 concepts written once, engine/tablebase-verified, ideally reviewed by a strong player. Write our own annotations (moves of historic games are fine to use; others' annotations are not).

## Our own ML components (Oct 18)
Rule: ship a heuristic first, replace it with a model only when it beats the heuristic on a held-out metric.
Buildable now from public data (no users needed):
- Mistake theme classifier: train on the Lichess puzzle DB (6.1M positions with theme tags, CC0) to tag user mistakes (fork, pin, back rank...). Metric: per-theme F1 vs rule-based tagger.
- Expected think-time model: from Lichess game dumps with clock data, predict how long strong players spend on a position; flag slow-obvious and rushed-critical moves. Metric: error vs eval-gap heuristic.
- Blunder-risk model: predict probability a player at rating R blunders in a position given clock; start from Maia-2 features, personalize later. Metric: AUC/log loss vs rating-only baseline.
- Grounded coach evaluation: hallucination rate on ACT-Eval, raw LLM vs engine-grounded + claim check.
Needs real users:
- Knowledge tracing / player model (IRT or Elo-style, later deep KT), like Duolingo Birdbrain. Metric: AUC on held-out attempts.
- Style embeddings + opening recommendation (collaborative filtering: players like you do well in X). Metric: predicting future results by opening.
- Notification timing (bandits), churn prediction.
Compute: train on a laptop or free Colab/Kaggle GPUs; serve in browser (ONNX Runtime Web) or on the free VM CPU.

## ML compute plan (Oct 18)
Laptop: Dell Inspiron 15 3511, Intel Core i3-1115G4 (2 cores / 4 threads, 3.0 GHz), Windows 11, integrated Intel graphics (no CUDA GPU). RAM not confirmed (this model usually ships with 8 GB).
- Laptop is fine for: data exploration with DuckDB/Polars on subsets, gradient-boosted models (LightGBM) on up to a few million rows, evaluation, ONNX export, the ACT-Eval coach evaluation (API calls), and later knowledge tracing.
- Not on the laptop: full Lichess monthly dumps (tens of GB compressed), CNN training on millions of positions, Maia-2 feature extraction at scale, running Stockfish over millions of positions.
- Free offload: Kaggle Notebooks (T4/P100, 12 h sessions, weekly GPU quota shown in account, commonly ~30 h) for CNN training and heavy preprocessing; Colab free as backup; Oracle free VM for overnight CPU extraction jobs before launch.
- Avoid engine cost: use only dump games that already contain Lichess %eval annotations (a small share of games) plus the Lichess eval DB, so no Stockfish runs are needed for training data. Stream-decompress dumps and keep only filtered rows as Parquet.
- Order: (1) puzzle DB to Parquet + rule-based baseline; (2) theme classifier v1 LightGBM on laptop, v2 small CNN on Kaggle; (3) streaming extraction of evaluated, clocked games; (4) think-time model; (5) blunder-risk model; (6) ACT-Eval coach evaluation; (7) ONNX export and integration. Track experiments locally (MLflow) and write a short model card per model.

- (Nov 12) E2b: theme classifier v1 is LightGBM on the laptop. The CNN (v2, E3) is skipped: LightGBM passed F1 0.80 on 6 of 7 pattern themes.
- (Nov 12) E8: models run in the worker with ONNX Runtime, not the browser (ADR 0014). Themes mix LightGBM and rules. The instant report stays model-free.
- (Nov 13) E7: coach eval runs on the Groq free tier, not Gemini. Gemini allows 20 requests per model per day. Writer qwen3.8-27b without thinking, judge gpt-oss-120b. ACT-Eval data is not public, so the method runs on our CC0 positions.
- (Nov 22) E7: skipped the $5 paid judge run. A paid judge would not fix the engine-depth errors behind the failed noise test. Details: `ml/model-cards/coach-eval.md`.

## Name and domain (Oct 18, deferred until there is a working product)
- Working name: Premove.
- DNS/RDAP check (Oct 18): taken: premove.com (since 2003, Network Solutions, expires Dec 2027), premove.gg and premove.ai (registered via Porkbun, no website on either per Shrish), premove.app (fleet management SaaS), premove.io. Appear unregistered (NXDOMAIN): premovechess.com, premove.co, premove.in, getpremove.com, playpremove.com, premove.club. Confirm at a registrar.
- SEO notes: Google treats .co/.io/.ai as generic; .gg and .in are country-targeted. Keyword-in-domain gives little ranking boost but helps clarity and click-through.
- Recommended: premovechess.com as primary, premove.in as an India redirect, optionally premove.co. Watch premove.gg/.ai in case someone launches a chess product.

## Positioning insight: "Different is better than better" (Oct 18, deferred until there is a working product)
- The axis of better in chess training is better analysis and explanations (Chess.com Game Review, Chessiro, D4, Aimchess). Do not compete there.
- Category of one: the chess coach for people who won't study chess; 10 minutes a day, proven in your real games.
- Onlyness statement draft: "Premove is the only chess trainer that proves your training shows up in your real games, in 10 minutes a day, for players who won't sit through lessons."
- Implications: lead marketing with the difference (habit, instinct, transfer proof, time management), not feature comparisons; build brand associations (instinct, quick daily ritual, "you used it" moments). Accuracy still has to be good enough: different only works if the coach is trustworthy.

## Phase B foundations (Oct 19)
Details and sources: docs/product/phase-b-decisions.md.
- Repo is private. It can go public later. GitHub Free gives 2,000 Actions minutes per month.
- Every task runs on `feat/<task>`. Main only receives work with passing tests.
- Secrets only in `.env`, gitignored from the first commit. gitleaks runs as a pre-commit hook and in CI.
- Coding, tests and git run in Claude Code. Cowork handles planning, research and docs.
- Worker queue: arq was approved, then found in maintenance-only mode. Taskiq chosen instead (approved Oct 19).
- Animation: CSS + Tailwind for UI motion, React ViewTransition for page transitions, Motion for the hero. No GSAP. Respect reduced motion.
- Local dev on Windows: Docker runs only Postgres and Valkey. api, worker and web run natively. A `full` Compose profile checks parity.
- Branch protection on private repos needs GitHub Pro. Get it free through the GitHub Student Developer Pack.
- Phase B runs as 8 sessions (0-7). See the session plan in docs/product/phase-b-decisions.md.
- Tooling: Python 3.13 with a uv workspace, Node 24 LTS with npm workspaces, openapi-typescript + openapi-fetch, mypy, pre-commit.
- Compose: postgres:18, valkey/valkey:9, api, worker, web. All images run on arm64.
- Schema v1: uuidv7 keys, text + CHECK for statuses, adds sessions, eval_cache and auth_tokens. No OAuth token storage.
- Eval cache is filled on demand. The full Lichess eval DB is too large for the free VM.
- Risk: the Cloudflare free plan caps a Worker at 3 MiB gzipped. Keep SSR small.
- (Oct 20) Plans use Claude Code plan mode, saved to plans/ via project-level `plansDirectory`. Cowork reviews each plan (docs/process/review-checklist.md) and each branch diff before merge. Guardrails in CLAUDE.md block unplanned dependencies and bloat.
- (Oct 20) Commits and PRs carry Shrish's name only (Claude attribution off in project settings). Claude Code permissions are project-scoped in .claude/settings.json: no pushes to main, no force-push, no merges. Issues raised in sessions go to docs/process/issues-log.md for Cowork review.
- (Oct 20) Session 2: asyncpg is the Postgres driver (psycopg async refuses the Windows default loop). The import module is `premove.importer` (`import` is a keyword). `require_user` rejects every request until sign-in ships. Module routers go in `MODULE_ROUTERS` in `premove/main.py`.
- (Oct 20) Session 3: the queue uses `RedisStreamBroker`, not `ListQueueBroker`. A stream broker redelivers jobs a crashed worker never acknowledged. The API sends jobs by task name and never imports worker code.
- (Oct 20) Session 4: `compose.yaml` starts postgres and valkey by default. The `full` profile adds api and worker from built images. `web` joins in Session 6. Postgres 18 data lives under `/var/lib/postgresql`. The worker healthcheck pings Valkey, because Taskiq has no HTTP port.
- (Oct 20) Session 5a: schema v1 splits into 5a, 5b, 5c to stay near 400 lines each. `games` is unique per (linked_account_id, provider_game_id), because two users can share a game. DB tests use the anyio plugin, not pytest-asyncio. Test fixtures refuse a database whose name lacks `_test` or matches DATABASE_URL.
- (Oct 20) Session 5b: a `move_analysis` row stores the eval after its move, from White's view. A mating move stores `mate = 0`. `games.result` is win, loss or draw from the account owner's view. `items.solution_uci` is a `text[]` of UCI moves. Ratings on `games` and a puzzle id on `items` wait until a session needs them.
- (Oct 20) Session 5c: `sessions.plan_id` is nullable, so sessions run before the first plan. Deleting a plan sets it to NULL and keeps training history. One session per user per local day. `item_ids` is a `uuid[]` without element FKs. `attempts` uses a composite FK (session_id, user_id), so an attempt cannot land in another user's session. The session model class is `TrainingSession`.
- (Oct 20) Session 6a: row 6 splits into 6a (app shell) and 6b (API client, `/healthz` page, Playwright, web container). shadcn uses Base UI and the `cn` package, with no components until a page needs one. `next dev` and `next start` bind to 127.0.0.1. Prettier and eslint run in npm scripts and the CI `web` job, not pre-commit. TypeScript stays on 5.x. The scaffold enables Cache Components, so 6b request-time fetches need Suspense or `connection()`.
- (Oct 21) Session 6b: `openapi.json` and `schema.d.ts` are generated and committed. The CI `web` job regenerates both and fails on drift. `/status` fetches `/healthz` on the Next.js server through `createApiClient`, so the API needs no CORS. Playwright runs in a new CI `e2e` job against the real API, Postgres and Valkey. Standalone output is on only in the web Dockerfile (`NEXT_OUTPUT=standalone`). The web image uses one build stage, because npm installs some packages under `web/node_modules`.
- (Oct 21) Phase C plan drafted in docs/product/phase-c-decisions.md: browser-side import and analysis, `packages/chess-core`, proposed engine switch to the `stockfish` npm package (license and loading), Diátaxis docs with ADRs, STE-lite plus Vale. Shrish decided all 8 on Oct 21: no deploy until Phase F, report kept in the browser.
- (Oct 21) Session 7: CI runs only the jobs whose files changed, from the branch diff against main. Main runs every job. Every Action is pinned to a commit SHA. Next.js build cache cut the web build from 11 s to 3 s. Dependabot runs monthly, grouped, with a 7-day cooldown. Valkey password and hiding the API docs pages move to Phase F. Phase B is done.
- (Oct 21) Session C0: docs moved into Diátaxis folders with `git mv` (product, process, reference, tutorials). `engineering-quality-and-risks.md` went to `docs/product/`. README run steps moved to `docs/tutorials/getting-started.md`. README keeps a short quick start. `plans/` keeps the old paths as a record.
- (Oct 21) Session C1: ruff `D` (Google) on, tests exempt. `eslint-plugin-jsdoc` checks web exports. ESLint now also runs in pre-commit (replaces the Session 6a note). Vale 3.22 runs from PyPI in pre-commit and CI lint, warnings only until C9. Lint for `packages/` waits for C3. Stay on ESLint 9. Dependabot ignores major updates for TypeScript, `@types/node`, ESLint, and minor and major for the Python and Node images. Pins listed in `docs/reference/versions.md`. Every Dependabot PR gets a Cowork review.
- (Oct 21) Session C2: browser import confirmed (CORS). Engine is the `stockfish` lite single-threaded build at 50,000 nodes, 4 workers (ADR 0011). A full report takes 100 to 150 s on a mid-range phone, so partial results after 20 games are required in C4 and C7, not optional.
- (Oct 21) Session C4: engine pool in `web/lib/engine/`, move list in chess-core. A second search with MultiPV 1 gives the eval after a move outside the top 2 lines (51 % of moves). The two-pass speed idea moved to C4b by the size rule. Phone: 43 s to the partial report, 88 s total for 699 moves. About 1,450 moves would take about 90 s and 180 s, so C4b goes before C5.
- (Oct 22) Session C4b: two-pass experiment in `/lab`, measure only. 10,000 node shallow pass, threshold 2 points: 31 % of moves flagged, blunder recall 98 %, mistake 97 %. Busy laptop: about 68 s partial and 138 s total for 1,402 moves, from 118 s and 253 s. Phone: reference 62 s and 148 s. Thresholds 1 and 2 at 10,000 nodes meet Decision 2 A. Cowork recommends threshold 1: recall 99 / 97 / 94 %, projected 47 s and 107 s.
- (Oct 22) Session C4c: two-pass in the engine pool, 10,000 nodes, threshold 1 (ADR 0012). Phone, `thibault`, 1,408 engine moves: 43.7 s to the partial report, 108.3 s total, 38 % flagged. The budget holds. The fetch took 9.6 s, so the visitor waits about 54 s from Fetch.
- (Oct 22) Session C5: the C5 row splits into C5 (engine and clock tags) and C5b (board tags, obvious moves, how-to). "Obvious" becomes "flexible" for several good moves, and C5b reserves "obvious" for easy critical moves. Shallow lines miss the criticality bar (precision 88.6 %, recall 84.2 %), so C6 picks a fix (ADR 0012, follow-up C5).
- (Oct 22) Session C6: the C6 row splits into C6 (move facts, rates, noise floor) and C6a (five cards, biggest leak, golden report). The noise floor run passes all six card rates, so the report keeps two-pass lines. `MIN_SAMPLE` is 20. A missed mate grades at least mistake.
- (Oct 22) Session C6a: self-rating asks strongest area, weakest area (middlegame, endgame, sharp, time pressure) and how often you play. Leaks v1: hangs piece, missed capture, rushed critical, time trouble, missed mate, at least 3 moves in 2 games. Play frequency needs 14 days of games. The golden report moves to `feat/report-golden` by the size rule.
- (Oct 22) Session C5b: obvious moves are a check evasion with at most 2 legal moves, a recapture, or the only legal capture. Cowork narrowed the check rule from any check evasion. Center gets a third value, mixed. `criticality()` stays gap-only and `splitObvious()` refines it.
- (Oct 21) Schedule: design session C6b before C7 (brief and checklist in docs/product/design-approach.md). C7 and C8 build to the chosen design. Phase F starts with a design polish pass. Phase E starts after Phase C and alternates with Phase D, about one ML session per two product sessions. Phase D and E session plans are written before C9 ends.
- (Oct 22) Design direction (Shrish): landing page as a short scroll story with chess motion that leads to the username box, subtle guidance then an open sandbox, web-first benchmarks, clear one-line message, Gen Z feel, no serif fonts, no mascot at launch (a premove motif instead). No sign-in for the instant report and the first training session. Progress stays in the browser until there is something to save. Phase D planning updates the journey. Details: docs/product/design-research.md, section 6.
- (Oct 22) Session C7a: Lichess-eval moves get a 10,000 node MultiPV 2 line search for criticality. Cowork moved the searches after all engine moves, so the partial report never waits for them. Phone check pending, merge does not wait. Reports stay in IndexedDB, one per username. Plain flow lives on `/report` until C7.
- (Oct 22) C6b paused. Stitch round 1 gave three directions. Shrish rejected all three (colors and type). Exports kept in his Downloads folder. Non-design work goes first: C7a (report flow, unstyled), Phase D and E session plans, then Phase E ML sessions. C7b and C8 build the UI after C6b resumes.
- (Oct 22) Cowork wrote the Phase D and Phase E session plans: `docs/product/phase-d-decisions.md` (D0 to D8) and `docs/product/phase-e-decisions.md` (E0 to E8). Each lists decisions for Shrish. E0 and E1 run first, because D4 needs the E1 puzzle table. Then about one E session per two D sessions.
- (Oct 22) Session E0: `ml/` workspace member, puzzle Parquet with split rule v1 (md5 of PuzzleId, 80/10/10), MLflow on SQLite. The puzzle file has an 11th column, DailyDate. The python CI job also installs the ML libraries, because uv syncs every member. ADR 0013.
- (Oct 22) Phase E decision 2 accepted: python-chess (GPL-3.0) in `ml/` and the D0 port, server and laptop only. Session E1 tuned the theme rules v1 on a fixed 20,000 puzzle validation sample before the first full run.
- (Oct 22) Session D1: the web app reaches the API through a Next.js `/api` rewrite, one origin, no CORS. The callback revokes the Lichess token. The browser call to `POST /guest-upload` moves to D5. Plan decisions 1 to 4 accepted.

- (Oct 20) Config rule: new variables go into `.env.example` with safe local placeholders. Until production, `.env` is a plain copy of it. Real values are written into `.env` in one run before production.
- (Oct 27) Phase E order: long jobs first. E2 splits into E2a (feature job, launched to run unattended) and E2b (LightGBM on the results). E4 (dump extraction on Kaggle) moves before Phase D's D2 and D3, which run while the jobs work. Shared job rules: sharded, resumable, progress file, manifest. Details: `docs/product/phase-e-decisions.md`.
- (Oct 27) Inputs from coach videos (Shrish's upload). Added: Noctie to the competitor map (closest overlap: training from your own games), conversion misses as a D4 item source, a stretch item question for the D4 review, essential endgames and "play it out" in the roadmap Later list. Skipped: claims already covered (retrieval practice, chunking, themed then mixed practice) and tournament-player advice.
- (Oct 28) Dev machine limits: the laptop's system SSD stalls and it has 8 GB RAM. Crashes follow memory pressure. Long ML jobs move to Kaggle (Phase E decision 6 changed to B). Compose services get memory limits. Docker never runs with the Claude desktop app. Rules in CLAUDE.md.
- (Nov 10) E2a: the Kaggle token is the new-style `access_token.txt` (CLI 1.8.0 or later), not `kaggle.json`. Phase E Kaggle setup updated.
- (Nov 22) Phase E closed. Both exit tests pass (`phase-e-decisions.md`, Exit check). The laptop SSD is replaced, so Cowork dropped the 3 GB free-RAM bar for laptop data builds. Docker stays off during them.
- (Nov 23) D2 part 1: setup values live in a new `training_settings` table, not in `plans`. `plans` is the weekly hidden plan, and setup values outlive a week. The cue is a time only. A text cue waits for a later session.
- (Nov 23) D3 part 1: the game store holds the raw Lichess export JSON line, not PGN. Both chess-core ports parse it, and it has what ADR 0014 needs. `games.pgn_key` is now `game_key`. D3 runs in four parts.
- (Nov 23) D3 part 2: the sync inserts 200 export lines per statement, near 10 MB at most. Each account runs in its own transaction, so a failed export leaves no half-imported account.
- (Nov 23) D3 part 3: split into 3a (pending list, analysis columns) and 3b (upload route). D3 now runs in five parts. Analysis state lives in `games.analyzed_at` and `games.engine_sha256`. Uploads go one game per request.
- (Nov 23) D3 part 3b: the API now depends on `premove-chess`, reversing D3 part 2. The server replays the stored game, so it trusts the browser only for engine output.
- (Nov 23) D3 part 4: the browser analyzes pending games on the home page, at most 20 per open. The pool keeps the shallow lines when the full pass runs, because the upload accepts only the 10,000-node search. The API accepts an empty upload for short games. Cowork decisions 1 to 3 accepted as recommended.
- (Nov 23) Chore: `next` goes from 16.4.2 to 16.4.6 for a security fix. `eslint-config-next` stays at 16.4.2. Bump the pair together at the next minor upgrade.
- (Nov 23) D4 part 1: the puzzle catalog reaches Postgres as a filtered gzip CSV from `ml`, loaded by `premove.puzzles.load`. Cowork changed the load from truncate to upsert, because part 3 adds a foreign key from `items`. Stretch item and rating start decided. D4 runs in three parts.
- (Nov 23) D4 part 2: Cowork added a warm-up rule. The warm-up is the newest game's error with a forcing best move, so sessions start with a likely win. The core count of 5 includes the stretch item. Shrish kept one PR at about 1,250 lines.
- (Nov 24) Coach and scale design (`coach-and-scale-design.md`). Sessions are built on open and prewarmed before the cue, not in a 03:00 batch. The browser imports new games on open, so the nightly all-accounts sync goes. Inside a session the user asks about a position in free text, and the coach answers on the board from engine facts with a claim check. Ideas met become concept cards that feed a Collection tab and the sandbox.
- (Nov 24) D4 part 3a splits in two PRs (Shrish took option B). 3a-1 adds the planner focus and the rating parse. 3a-2 adds the migration and the store. Focus values are the four own-game kinds.
- (Nov 24) D4 part 3b: Cowork made stale a read-time check against `games.analyzed_at`. Uploads write nothing to sessions. Used puzzles stay out for 180 days, not forever. 3b splits at the Valkey cache.
- (Nov 24) D5: four PRs (API, logic, board, screen). Cowork accepted all six decisions. "Concept met" cards move to Concept cards. The guest first session becomes D5 guest, before D6. The D3 follow-up moves after D5 guest. The rating reads the first attempt per item and leaves skips out.
- (Nov 24) D5 part 2: split into 2a (threat, judge, line, hints) and 2b (why, choices, focus), as the plan allowed. Cowork added: the close item never drops. A dropped item saves as skipped with `time_ms = 0`.

## Open decisions
- How the week-1 win (free pieces given away per game) is shown in the UI.
- Skill taxonomy (~30 skills) and how motifs are detected.
- Pricing and what stays free.
- Minimum age and data policy (many chess players are minors).
- Final name and domain purchase (after a working product).
- (Nov 25) D5 part 3: Cowork moved the threat search on demand (hint 1 or why check). The clock starts when the board accepts moves. 3a built the board, clock and stepper.
- (Nov 25) D5 part 3b: phone check settled as Android over USB port forwarding. Close-item wrong moves reach hint 1 through the threat search.
- (Nov 26) D5 part 3c: phone check moved to Wi-Fi (USB blocked). Dev-only allowedDevOrigins added. Phone medians pass.
- (Nov 26) D5 part 4 plan: a reopened started session replays from item 1. Saves pause after 3 retries with a Retry button.
- (Nov 26) D5 part 4b: the which-blunder e2e fixture hangs the queen (1. e4 d5 Qg4). The 3 spec runs happen in CI reruns, not --repeat-each.
- (Nov 27) D5 guest plan: Cowork added a guest close that replays the warm-up. Part 1 ports the planner with a shared golden file.
- (Nov 27) D5 guest part 2: the guest record lives in IndexedDB. `/session` plays it when signed out. Saves stay on the device.
- (Nov 27) D5 guest part 3: sign-in uploads the guest attempts once, with kind, role and origin. They stay JSONB until the D3 follow-up.
- (Nov 29) D6 part 1: push endpoints must be on a browser push host. Max 5 per user. Part 2 review items R4 to R7 live in the plan.
- (Nov 29) D6 part 2 split into 2a (sender, browser fixes, PR #97) and 2b (cue job, prewarm). Review widens the reminder window to 30 minutes.
- (Nov 30) D6 part 2b: the cue instant is the local date plus `cue_time` in Postgres. No minute math. A spring-forward gap cue still sends.
- (Dec 1) Timezone aliases: `users.timezone` holds only canonical zones. Four System V names map as in tzdata 2024b.
- (Dec 1) Skill tree proposal v3 in `skill-tree-design.md`, not decided. Four axes set the starting type. Lessons drive evolution. It adds an optional long session and Maia license facts.
- (Dec 1) D3 follow-up PR 1: new store keys carry the account id. A game two users share is stored twice. Old rows keep the shared key.
- (Dec 1) D3 follow-up PR 2: `/session` imports on open. Its signed-in end screen quits the session engine, then analyzes pending games.
- (Dec 1) D3 follow-up PR 3: the nightly sync is removed. Shrish took option A. The server import fallback and the shared limiter wait until server-side analysis exists.
- (Dec 1) Coach gateway PR 3: the claim check reason words are "because" and "so that". "which" opened only plain relative clauses on validation.
- (Dec 1) Coach gateway PR 3 splits. 3a merges the eval tooling now. 3b writes the card after both test runs reach 100. Coach modules stay frozen until then.
- (Dec 1) Concept cards: a card unlocks on a played attempt, solved or failed. A skip unlocks nothing (Cowork review).
- (Dec 1) Concept cards: a session card shows only new concepts after an item. The end screen names the concepts met once (Cowork review).
- (Dec 1) Focus check-in: the which_blunder evidence names moves, not the person: "{n} of your moves were blunders" (Cowork review).
- (Dec 1) Focus check-in PR 2: the game count comes from the move query. `_key` raises instead of asserting. The today docstring rewraps. A double tap saves once (Cowork review).
- (Dec 1) Focus check-in PR 3: home shows the check-in link above "Today's session" when due. An active focus shows under it. The loading line keeps its height (Cowork review).
- (Dec 1) Maia license: the author confirmed by email that Maia-2 blitz and rapid checkpoints are MIT. Maia-3 checkpoints are AGPL-3.0, so Premove uses Maia-2 only.
- (Dec 2) F5 PR 2: the per-user rate limiter fails open behind a 30 s breaker. A Valkey outage costs one timeout per process, not one per request (Cowork review).
- (Dec 3) F6 PR 3: the privacy page ships with no contact section until a dedicated project address exists. Deletion clears only the premove IndexedDB database on the device (Cowork review).
- (Dec 3) F7: authorization cases live in api/tests/test_authz.py. Every new signed-in route needs a CASES entry, or the guard test fails. Seed helpers live in api/tests/user_seed.py (Cowork review).
- (Dec 5) CC2 PR 2b: Chess.com adds the clock increment on every move, the first included. `Game.provider` selects the rule in `timeSpentCs` and `time_spent_cs`. Lichess keeps no increment on each side's first move (Cowork check of real 3+1 games).
- (Dec 5) Google e2e: Google OAuth URLs are settings. Production refuses non-default values. E2E signs in through web/e2e/fake-google.mjs (issues-log option a).
- (Dec 5) CC3: a guest upload with no link on its report site answers 409 and waits. It no longer refuses at once. A saved full Chess.com report never refetches.
- (Dec 5) F2a: v1 token card sets controls to a 14 px radius, not a 32 px pill. The horizon follows the v1 SVG projection. The build needs network to Google Fonts (F8 row).
- (Dec 6) F3a: the v1 States tokens (error, focus, disabled, hover, pressed) replace the F2a provisional styles. The board shows the hatched last move, selected frame, legal dots, capture rings and check. Premove marks and the hint arrow wait for their features. Square focus is an inset ring, so edge squares never clip it.
- (Dec 6) F3b: the end screen lights `round(8 × solved ÷ total)` route squares. Any solve lights at least 1, and any unsolved item caps it at 7. Dropped items do not count, skips count as unsolved. Setup follows v1 Account screen 16, since v1 has no setup screen.
- (Dec 6) F4: the horizon route fades in once, opacity only, and shows the final frame under reduced motion. The report kind tag reads Full report or Partial report. Page transitions wait for a later pass.
- (Dec 6) F8a: rollback.sh with no sha picks the newest deploy of a different commit. The fonts preflight runs only before an image build. The A1 limit stays unverified until the F8b console check.
- (Dec 6) dev-scripts: dev-only allowedDevOrigins now covers 192.168, 10, 172 and trycloudflare.com origins. Hand testing uses tools/dev-up.ps1.
- (Dec 7) Phase F is on hold: no budget phones for F12a. F8b to F12 wait. Phases G and H go ahead, starting with H0. Builds now run in one thread that codes and self-reviews, replacing the Cowork review step.
- (Dec 7) H0a: dump positions v2 keeps both players rated 800 or more and adds `mover_id`, `opp_id` (md5 key of the lowercased name) and `played_at` (game start in UTC). v1 stays the input of E5 and E6.
- (Dec 9) G0: coach eval v2 fails the 3% gate at 5.4% (grounded_post). G1 starts from the audit findings in plans/g1-inputs-from-g0-audit.md. The 10-answer completeness audit was skipped.
- (Dec 9) Coach design accepted: the verified fact graph (plans/coach-verified-fact-graph-design-2026-12-09.md). The engine and code build and certify facts and the answer plan. The LLM only phrases it. Chat covers vague questions with at most two clarifying turns, then always answers. The old G2 (coverage) becomes G2a to G2f, and G3 (position chat) becomes G3a to G3d. One H session follows every two G sessions.
- (Dec 9) G1a: coach hanging, pin and discovered facts use legal moves (`premove_chess.relations`, SEE). The judge checks them without that code. `board_tags.hanging_pieces` stays as it is, so E-phase labels do not move.
- (Dec 9) G1b: coach engine facts need two depths to agree (100,000 nodes and the Lichess cloud eval or 300,000 nodes). Template arm on the E7 pairs: 9.5% to 2.6%. The cloud eval DB covers openings only. The API stays on one depth until the browser adds a second pass (G2c).
- (Dec 9) G2a split in three: G2a1 Python relation map (fork, skewer, battery, sole defender, overloaded, blocks), G2a2 agreement per kind and the hanging rule, G2a3 TS port.
- (Dec 9) Server engine fallback is a pending decision, made after F12 timing data. Proposal: browser engine stays default, an Oracle VM lane for slow devices only, behind the capacity governor (architecture-stack-and-costs.md).
- (Dec 9) G2a2: relation facts carry typed claims. Agreement on 210 eval positions: 12 kinds at 100%, saves 98.0% and hanging 80.0%. Hanging and saves are held until G2e.
- (Dec 9) G2a3: relations ported to chess-core TS. Python and TS both pass fixtures/relations.json (33 cases).
- (Dec 9) G2b: tablebase facts for 7 pieces or fewer. Exact eval wording and a result-change fact. The client uses tablebase.lichess.org, since .ovh fails TLS behind some firewalls.
- (Dec 9) H2: one user cannot prove transfer within 8 weeks (80% power needs 250 attempts per window for a 10-point drop). The card recommends per-user transfer text that reports direction and sample only, and cohort claims with 500 users per arm against matched non-users. No CUPED.
- (Dec 9) G2c1: probes remove knights, bishops, rooks and queens one at a time, then pairs of the top 5 by effect, plus the null move. 20,000 nodes each. /lab/probes times them.
- (Dec 9) G2c2: the coach request carries up to 40 probe results. The 4 KiB body cap still fits the largest valid request, and a test keeps it so.
- (Dec 9) G2d1: the answer plan is the move, its grade and the best move, then reasons by impact until 80% of the largest stake, at most 4 items. Sentence check v2 adds polarity words and replaces only the failed sentence with its template.
- (Dec 9) H1a: learner models miss the 0.72 AUC gate (0.655 best) but calibrate within 1 point. Single-concept Elo starts the planner. Item difficulty is the missing term. Implicit attempts show no forgetting.
- (Dec 11) H1b: FSRS-6 on repeats ranks a little better than the gap alone. It predicts 89% recall where players find 74%. Fixed interval rates calibrate. No FSRS scheduling until users give real reviews.
- (Dec 11) G5a: 11 concept detectors from the board alone, cited to the Chessprogramming wiki. Backward pawns leave out isolated ones. Holes use files c to f only. Weak back rank waits: it needs mate threats.
- (Dec 11) G2e1: threat and prevention facts come from null-move probes at both depths. Only capture or check threats count. A reason word needs a certified fact. Prevents agrees 97.1% with the judge, so it is held.
- (Dec 11) G5b: the 11 concept detectors in TypeScript. Both ports pass concepts.json and its colour mirror. Pawn attacks use geometry, as python-chess does.
- (Dec 11) G5c: 9 pawn structure classes from pawns alone, each named for the side that holds it. Patterns follow the Wikipedia pawn structure diagrams. Open and closed centre stay in board_tags.center.
- (Dec 11) G2e2: refutation is a forbid probe. For a mistake or blunder, forbidding the reply must raise the mover's win chance by 10 points at both depths. Refutes agrees 100% with the judge (26 of 26).
- (Dec 11) H4: G12 is a go. Maia-2's top 3 hold a move within 50 cp of the best after 80% of mistakes at 1200 and 1600. Maia odds rank puzzles at rho -0.47.
- (Dec 11) G2e3a: the coach request carries up to 6 probe positions and 2 forbid probes. The API checks every FEN, line and forbidden move, and keys rows by position so move counters never miss. Body cap 8 KiB.
- (Dec 11) G2e3b: the browser searches the threat pair and the forbid probe, up to 3 extra searches per explained move. Prevention positions are not searched while prevents is held.
- (Dec 12) G2f1: kept coach facts show 0 errors in 273 on 200 fresh pairs (95% bound 1.1%). The keep rule bounds the kept pool, not each kind: no kind reached 149 clean facts. Held kinds stay hanging, saves and prevents.
- (Dec 12) H5: Stockfish 11 and 15 eval traces give three weak labels: threats, king safety and mobility. Each falls by 25 cp against the best move in 11% to 32% of positional mistakes in every band. Pawn terms move in 3% or fewer.
- (Dec 12) G2d2 stops at 53 pairs on prompts v6 (plan and template both 1.8% error). G2f2 runs the template and plan arms on the 200 fresh pairs with prompts v8 and decides G2d3.
- (Dec 13) G5d: concept detectors against STS v6. 7th rank passes (44%, lift 72). Open files (25%) and knight outposts (29%) miss the 40% gate: no diagonal detector, and STS3 includes repositioning. Detectors stay board facts, not move reasons.
- (Dec 13) G2c phone timing on a mid-range phone: 24 to 26 probes take 2.4 to 2.9 s on one worker, about 105 ms each. Prewarm covers it. Budget phones wait for F12.
- (Dec 13) G5d hand labels: board-rule findings all true, structures 4 of 10. Holes, outposts and files often true but meaningless in sparse endgames. G5e tightens them before the coach states them.
- (Dec 13) G5e: holes need a usable square, an enemy knight or matching bishop, and a pawn beside. None in pawn-sparse endgames. Outposts need a knight or matching bishop, rim squares sort last. IQP and Maroczy need the enemy d-pawn they act on. Structures agree with 8 of 9 labels.
- (Dec 13) Research loop runs on its own: Monday and Thursday cycles, self-approved plans within the settled choices, queue in plans/research-queue.md. Shrish gets a digest. Design loop gets engagement findings.
- (Dec 13) G5e part 2: files count only when a rook or queen can use them. Open diagonals added. Structures hide when either side has 2 or fewer pieces. Each concept keeps its own threshold.
- (Dec 13) G5e part 3: Claude labels each round in two passes, Shrish audits a sample. On the G5d set, verdict kappa is 1.0 and meaning agrees on 120 of 129.
- (Dec 13) G5f: reach counts the moves a piece needs to a square or file. Filtering holes and outposts by reach dropped squares Shrish marked correct, so reach stays a stated fact.
- (Dec 13) G5f part 2: a knight move that brings a knight one move from an own outpost counts for STS3. STS3 now passes its gate.
- (Dec 13) G5f part 3: pawn levers (a push that attacks an enemy pawn) explain 86% of STS1 best moves. Routes and levers join the label rounds.
- (Dec 14) G5g: a remove-the-concept engine probe does not tell meaningful findings from the rest (AUC 0.44). The coach keeps the reach test alone.
- (Dec 14) G5h: contrasting pairs picked by meaning and reach. 24 of 30 are clear, under the 85% gate. Tactical boards spoil the rest.
- (Dec 14) G5h round 2: a quiet-position filter halves the tactical A boards. Still 24 of 30 clear. Reach misses castling and moving blockers.
- (Dec 14) Contrasting pairs: Shrish matched Claude on 10 of 18. Reach ignores losing trades on arrival. Safe reach goes to the research loop.
- (Dec 14) G5i: safe reach by static exchange fails its gate. It prunes good pairs and labelled squares. The picker keeps plain reach.
- (Dec 14) Research loops split: the research loop runs ML and detector research only. Product, UI/UX and engagement research runs in the design loop.
- (Dec 14) Safe reach plan: reach counts a piece only if it keeps its material on arrival and on the way (SEE). Queued above the pair differential plan.
- (Dec 14) G5h round 3: the one-story check and wide reach fix board B. Board A still rewards losing trades. Contrasting pairs stop offline.
- (Dec 14) G5j: engine lines never use a not-meaningful finding, but miss half the good ones. Concepts stay ungated.
- (Dec 14) G5k: king routes fail the STS11 gate (15.7% of best moves). King reach stays a fact the coach can state.
- (Dec 14) G5l: label round 2 finds 171 not-meaningful square and file findings on 50 new positions. Relevance work can restart once Shrish checks the 40-item sample.
- (Dec 14) Explanation combiner plan: a calibrated model combines today's failed signals. Code, not an LLM, ranks a move's certified reasons.
- (Dec 14) Combiner plan adds GM reasoning: contrast with the second-best move, threat stopped, dynamic before static, and a rule-order baseline.
- (Dec 14) Research cycles add a frontier step. External labels (MATE) and Maia-2 teaching value planned. Lichess study text rejected: no licence.
- (Dec 14) Outside human testers deferred by Shrish until the queued ideas are built and tested. Gates use Claude labels plus his sampled audits.
- (Dec 14) G5m: the finding model fails its gate by small margins. Piece count still explains most of Shrish's labels. Concepts stay ungated.
- (Dec 14) Shrish lifts the Phase F hold for design screens only, the D rows in plans/design-queue.md. Other Phase F work stays on hold.
- (Dec 14) D4 weekly rhythm: home shows the v1 knight journey. One hop per completed session, Monday weeks, weeks kept as a total, no day streak. Guard: the short-session share query.
- (Dec 14) Public annotation text: Shrish accepts the licence risk. Training and labels only, text deleted after tagging, never shown. Puzzle themes become the second key for tactic facts.
- (Dec 14) G6a: MATE strategy text is a rule template. The move type sets the group, a random sentence fills it. MATE dropped as a label prior.
- (Dec 14) D2 focus cue and game receipt: the session end shows one if-then cue for hanging pieces. Home shows a receipt from a game after the first session, held or missed by engine grade and the board detector, with its sample. The 50-receipt audit is follow-up D2a.
- (Dec 14) G6b: puzzle themes fail as the second key for relation facts. Reads blame our facts first: checking forks, forceless pins and skewers. Fix list in the plan.
- (Dec 14) G6c: relation facts fixed from the G6b reads. Checking forks and discoveries now count. Forceless forks, skewers and pawn pins drop. Theme gate still fails on untagged pins.
- (Dec 15) G6d: the pin fact drops pins that hold nothing. The theme check scores created pins only. Pin fails the gate on both rates. A read of 50 king pins finds 39 real, one short of the pass mark. The false ones break by taking the pinner.
- (Dec 15) G6e: the pin fact drops pins the pinned piece breaks by taking the pinner. A fresh read finds 50 of 50 king pins real. Pin is limited in scope: it states pins a move creates.
- (Dec 14) D6 hint ladder: a coach question from engine facts, then marked squares, then the move. The move unlocks after one wrong try after the marks. Items solved at step 3 return 3 days later in a core slot. `hints_used` already logs the step, no migration.
- (Dec 15) D2b, D16, D4b motivation copy: the receipt says Not yet and gives the cue as the next step. The closed-session line and report leaks name the chance. This week shows positions solved, hidden at 0.
- (Dec 15) D2a receipt audit: 14 of 50 receipts wrong, gate fail. Held receipts are all right. Not yet blames even trades, pinned attackers and checks. `moment` needs legal captures and a net loss before D9.
- (Dec 15) D2c receipt fix: loose now means a legal capture that wins by SEE. A Not yet move must lose more than it took. A new audit of 50 receipts finds 0 wrong, gate pass.
- (Dec 15) D13 today's focus: Today offers two themes and marks the coach's pick with its evidence sentence. Each user gets choice or assigned for 14 days, logged in `focus_offers`. No reward either way.
- (Dec 15) D2d receipt margin: Shrish agreed on 8 of 9 answered D2c items. Both misses were 1-pawn captures. A Not yet piece must now lose 2 pawns or more. A Held receipt names a free capture. A new audit of 50 finds 0 wrong.
- (Dec 16) D7 cue reminders: the daily reminder goes out on 70% of user-days and is held on the rest, logged per user-day in `cue_reminders`. A fresh receipt moment becomes an offer: "Want to look at it?". No loss words.
- (Dec 16) D9 card ladder: cards climb met, practised (3 solves on 2 days) and seen in your games. Only a held receipt in a rated game reaches the top step and the accent edge. `games` stores no rated flag, so the stored export line answers it.
- (Dec 16) D3 find the punishment first: on an own-game item, a wrong move in the predict arm asks for the opponent's best reply before the refutation. The arm is fixed per user and item. Every own-game attempt logs its arm in `events`.
- (Dec 16) G6f public annotations: 532 board-checked rows from 54,509 Lichess study comments, gate fail on the 3,000 count. Read pass, 76 of 100. Text deleted. Counts kept as G12 evidence only.
- (Dec 16) D14 reminders that fade: after 5 days in a row of sessions started in the hour before the cue, the end screen offers to stop the reminder and says the habit holds on its own. One tap turns it back on. The same place now has the off control D7 lacked.
- (Dec 16) D18 end on a solve: with no close item, the likeliest puzzle ends the session. In the card arm the end screen shows the knight hop and tomorrow's position, blurred, with a templated question. The next open starts on it. Arm per user for 14 days, logged as `end_card` in `events`.
- (Dec 16) D10 train a card: met cards on the Collection page link to "Train this, 3 minutes", 4 positions of the idea, own games first. Stored as a card session with `concept_key`. One hop, no end card, no change to the daily session. The page says so plainly when fewer than 4 positions exist.
- (Dec 16) D11 ghost of your past move: after a correct own-game answer, the ghost arm shows the game move as a faint piece with "Dec 2, you. Today, you." The game move, not an earlier wrong try, since only the game move is stored. Both arms logged in `events`.
- (Dec 16) D20 how sure: the sure arm shows "Play, sure" and "Play, guessing" under the board, sure pressed, so the common move keeps two taps. A sure first miss raises the coach question. Sure misses return after 7 days, guessed solves after 2 days. Home shows the calibration line after 20 answers. Arm per user for 21 days, logged as `how_sure`.
- (Dec 16) D17 your rule in your words: after a correct answer on a practised card, the prompt arm asks "In one line, what is the rule?" once per card. Skip is one tap. The rule shows on the Collection card and is quoted back after the card's later items, "Your rule, Dec 2:", never before the answer. Arm per user and card, both logged.
- (Dec 16) D21 name the idea after a solve: daily items already show no idea before the solve, so the plain arm keeps today's screens. The name arm asks "Which idea was it?" with three tactics chips after a correct answer, then a coach line from the detector rule. It shows before the D17 rule prompt, which names the card. A right name meets the asked card.
- (Dec 16) D22 seams on old games: no screen listed a signed-in user's games, so D22 adds `/games`. A seam joins a Not yet receipt to a later Held receipt of the same piece kind. The Held game is rated and after the first completed session. One to one, oldest first. Pairs are stored, so seams never fade. Plain arm sees plain tiles for 4 weeks, then its stored seams.
- (Dec 16) D22 PR 2: "Your games" on home opens `/games`. Each game shows its own moves as tiles. A mended tile gets a static accent line at its foot. A tap shows Then and Later boards with their lines under the strip. No red anywhere, no motion.
- (Dec 16) D20b and D18b audit fixes: the How sure? toggle starts with neither button pressed, and an untouched try logs no confidence. About 1 in 5 end-card sessions ask "How was today's session?" with Good, Fine and Hard, in both D18 arms
- (Dec 16) D23 watch the first one: the first item of a tactics card new to the user is a worked example in the example arm. The coach plays the stored line in 2 or 3 steps and ends on the detector sentence. "I know this one" plays it as usual. Bands from the curriculum doc skip it at 1200, 1500 or 1800 per card
- (Dec 16) D24 thin data feels like a start: under 5 imported games, the home leads with a start card. One certified moment from the games there are, held first, then "Positions like yours" for the bank puzzles, then a 5-step bar, "3 more games and they lead every session." The moment meets the hanging-piece card, and Collection shows it first, "Met in your games." No arm. `thin_start` marks the cohort.
- (Dec 16) D25 Monday column: on Monday in the user's timezone, Today opens with last week's best certified held move in a rated game. Best means the most valuable piece kept safe, then a free piece taken, then the newest game. One paragraph from the receipt template and the week's counts, one idea to watch from the piece left loose most. A week without a held move shows an earlier one. Column or plain arm per user for 4 weeks, both logged as `monday_column`
- (Dec 16) Shrish approved the D23 worked-example bands: 1200 for mate in one and hanging piece, 1500 for fork, pin, mate in two and back-rank mate, 1800 for the rest. His audits agreed with Claude on all 40 round 2 findings and all 10 D2d receipts.
- (Dec 16) Shrish put design and animation work on hold, the hero included. The build loop works on the core product: the coach comparison, the coach and detector G rows, and the H rows.
- (Dec 16) G7 similarity keys, part 1: each catalog puzzle gets a detector theme set, structure classes from the solver's side, a material signature (queens, rooks, minors) and a board phase in `puzzle_keys`. Siblings share a theme and the phase, sit within 200 rating points and rank by exact themes, material and structure. In 30 audited queries the top sibling trained the same idea 26 times and the same theme with another pattern 4 times. Retrieval, recurrence and the memory line come in part 2.
- (Dec 16) G4 why check before the answer: in the on arm, the item asks "What does the best move do?" with three options before the board opens. The pick shows one line with the true reason, then the user plays. The answer needs the engine's best line and the stored solution move to agree, and a mate must replay to checkmate. Each false option shows in no engine line, not in the stored line and not on the board. On or off per item. `attempts.why_arm` and `why_right` hold the result.
- (Dec 16) G7 part 2: a coach memory line counts the games where the user missed the item's idea, from stored engine lines. It names one theme and that theme's count, never a sum. The item's own move never counts. Siblings stay a store function for G9.
- (Dec 17) G6 outpost contrast: a mistake counts as an outpost miss when the best move puts a knight or bishop on an outpost and the played move does not. Two audits of 30 dump mistakes read 13 and 18 as outpost stories, under the 24 the gate needs. Strategy cards stay locked to tactics and tags until a later round passes.
- (Dec 17) G6 round 3: rule v3 also keeps the outpost piece on its square through the best line and drops a reply line with a quick capture. The read gave 17 of 30, under the 24 the gate needs. Outposts stay offline. The next concept is pawn weaknesses the played move creates.
- (Dec 17) H3 part 1: Maia-2 rapid exports to ONNX with no loss. fp16 (42.5 MB) keeps 99.95% of top-1 moves on 10,000 positions and is the browser candidate. Dynamic int8 keeps 86.6% and is dropped. On the laptop, WASM runs fp16 at a p95 of 76 ms with a 575 MB peak. Phones, WebGPU, the fallback and the kill switch come in part 2.
- (Dec 17) G8 part 1: the user and each puzzle item carry an Elo rating. One shared rule moves both after the first unaided try, with H1a's step K / (1 + 0.05 n). Replayed on H1 data it gives H1a's numbers exactly: AUC 0.655, calibration error 0.41 points. Hinted solves count as misses. The planner and the 70, 80 and 90 arms come in part 2.
- (Dec 17) G6 option C: a mistake counts as a pawn weakness story when the played move leaves an isolated, doubled or backward pawn and the best line leaves none. The read gave 8 of 30, under the 24 the gate needs. Most misses are levers, tactics, king safety or a pawn that was weak already. Pawn weaknesses stay offline.
- (Dec 17) G8 part 2: the planner picks puzzles by predicted success. The user rating is the game-rating prior plus the learned offset. A puzzle uses its stored item rating, else its puzzle rating. Core puzzles aim at 70, 80 or 90% by a per-user arm. Each rated daily try logs `success_target` with the predicted chance.
- (Dec 17) G9 part 1: a miss opens an FSRS card for each detector theme of the item. Any later first try at the theme grades it: a miss is Again, a solve within 5 s per move Easy, within 15 s per move Good, slower Hard. Waits run 1 to 30 days. The planner re-tests due cards with siblings in part 2.
- (Dec 17) G9 part 2: a due theme card puts one sibling puzzle in the session core, after any D6 or D20 return. One re-test per session at most. It never shows the missed board or a position already in the session. Returns never grade a card. The screen shows it as a normal core puzzle.
- (Dec 17) H6: the G7 keys stay the sibling rule. On 20k puzzles their motif P@10 is 0.547. ChessLM gives 0.164 and the Maia-2 penultimate layer 0.202. Maia-2 as a tie-break inside the keys adds 1.4 points, under the 5-point bar. No pgvector.
- (Dec 17) G10 transfer proof: the Monday column's watch line now names one leak family: fork, pin or free piece. It gives the found counts before and since the first completed session. A direction needs week 3, 4 rated games and 5 chances per window, and a change over the H2 noise floor. It never claims a cause. Close leaks swap by a logged draw.
- (Dec 17) G11 engine cache: the guest report keeps engine lines on the device. A returning guest's report reuses them and runs no search for a repeat position. No screen change. A private window runs without the cache.
- (Dec 17) G13 loss review: when the newest game on Your games is a loss, the review arm sees one link: review the critical moment, 2 minutes. It plays up to 2 of the game's largest drops as an extra session on the train page. The control arm sees the list as before. A server setting hides the offer.
- (Dec 17) H3 part 2 Maia worker: Maia-2 runs in its own web worker through ONNX Runtime Web. A build flag turns it on and stays off by default. Off, unset or broken, every caller gets "unavailable" and keeps working. No screen uses it yet.
- (Dec 17) Shrish approved shipping the fp16 Maia-2 file (42.5 MB) and raised the H3 phone budgets to 600 MB worker memory and a 45 MB download. Latency budgets stay. Phone timing still gates G12.
- (Dec 18) G12 human-optimal hint: on own-game items, half the items may point the hint ladder at a move players near the user's rating find, confirmed by the engine within half a pawn. It reuses the hint card. Maia-2 is off and no phone passes the gate yet, so every user still sees the engine hint.
- (Dec 17) c9 PR B positional hint ladder: three named facts for quiet items (weak pawns, worst piece by safe squares, the opponent's null-move idea). Claude's read gave 3 of 30 items where every rung pointed at the best line, under the 24 the gate needs. Weak pawns helped on 3 of 24. Every item keeps today's hint ladder.
- (Dec 18) c9 PR A graded scoring: own-game solves get a score. Full credit within 2 win-chance points of best, partial to 0 at 5. Today's judge already accepts any move under 5 points, so "correct" stays as is. A server flag stores the score, and a partial score grades Hard for re-tests. No screen shows it yet. Gate: 57% of 200 quiet items had a second move within 2 points.
- (Dec 17) c8 slow slides: positional loss arrives over several quiet moves. 27 of 30 slides read as positional, but detectors name only 6. The coach will show slides by moves and net loss, without a concept name.
- (Dec 17) c8 PR 2 slow slide leak: the report leak card can add one line, such as "In 4 of your last 20 games your position slipped over several moves with no single big mistake, mostly in the middlegame." It names no concept. A build flag keeps it off. The report analyzes moves from the middlegame on, so it sees no opening slide yet.
- (Dec 17) c9 PR C two-futures reveal: from a slide's worst move, the engine plays the best and the played line until a visible gap or a detector difference. Claude's read gave 8 of 30 reveals with a visible change, under the 24 the gate needs. Most stopped at the first ply. No reveal reaches the session player.
- (Dec 17) c9 PR C round 2: later, quiet stops and lasting findings gave 14 of 30 reveals with a visible change, under the 24 the gate needs. The next PR shows both lines with engine evals and names no change.
- (Dec 17) c9 PR D two futures as engine lines: after an own-game item with a game move, the session player steps through the game move line and the engine line, 6 plies each. It ends with both depth 12 win chances and says which line keeps more. It names no change on the board. A build flag keeps it off. Slide items are not in sessions yet, so it runs on which-blunder items and ghost-arm better-move items.
- (Dec 18) G2f2 and G2d3: on 200 fresh pairs the template coach errs on 1.7% of claims and the plan on 2.9%. The plan misses the 2% gate, so the API coach keeps the template.
- (Dec 18) G2f3 plan check v3: the plan writer rarely adds ideas, pieces or outcomes. Of 27 wrong plan claims in G2f2, 1 came from the writer. The judge invented 14, and the deeper engine disagreed with the fact on 12 others. Check v3 drops one-fact "because" filler. Replayed offline, it lowers the plan error from 2.9% to about 2.8% of claims.
- (Dec 18) Judge v10: the judge keeps only squares and pieces its sentence names. The score splits engine disagreement from writer error. Replayed on G2f2, plan error falls from 2.9% to 1.8% and template error from 1.7% to 1.6%. The gate still uses total claim error.
- (Dec 18) c11a combiner v2 PR 1: the concept EBM learns the mover's win-chance gap from what the played move changed against the engine's best move. 36 inputs: 13 detector kinds per side, 8 tactical deltas and 2 levels. The dump has no best move, so a Kaggle job searches 20,000 nodes per line. On a laptop sample 29% of moves are quiet.
- (Dec 18) c8 PR 4 slide items: a slow slide in an imported game gives one daily item, its worst own move. The item asks for the best move and names no concept. At most 1 per session, behind `slide_items_enabled`, arm G14. No new kind, so no migration.
- (Dec 18) c9 shape D item mix: the planner splits own-game slots by slide games against sudden-loss games in the last 20. Positional sources get 15 to 50%. Arm G15, behind `slide_items_enabled`. Position type rotation waits for a classifier.
- (Dec 18) c9 shape E play-it-out gate fails. Over 8 moves from 50 slide starts, Maia-2 two hundred points stronger gains 3.8 points, under the bar of 5 points. Sampled moves turn quiet starts tactical. Best play gains 27 points, so the partner is beatable. Round 2: the partner plays Maia-2's top move.
- (Dec 18) c9 shape E round 2 passes. With Maia-2's top move instead of a sampled one, the partner 200 points stronger gains 14.6 points over 8 moves. Both bands pass. Best play still gains 24 points. Next: plan the play-out session step.
- (Dec 18) c9 shape E play-it-out step, PR 1: the slide item carries a G16 arm and the user's rating. Attempts report the step in a `play_it_out` event. The browser rules come in PR 2, the screen in PR 3.
- (Dec 18) c9 shape E play-it-out step, PR 3: after a slide item in the play arm, the user may play 8 moves against Maia-2 at their rating plus 200. The end text gives two win chances. Behind `NEXT_PUBLIC_PLAY_IT_OUT_ENABLED`, and the Maia-2 device gate.
- (Dec 17) Research cycle 9: ACT-Eval gold atoms are now public. Code is MIT, annotations CC BY 4.0. The Nov 13 note no longer holds. We use the atoms offline for a recall check. We do not run their judge, which needs a paid API.
- (Dec 18) Cowork setup: a second Claude account joins. docs/process/cowork.md holds lanes, handoff rules and standing rules; docs/process/loops.md holds loop structure, setup and Claude Duet use; plans/claims.md is the lock board. Account B runs build and research this week.
- (Dec 18) ACT-Eval recall check: certified facts cover 19% of 252 expert reasons (bar 40%). The next detector target is threat or defence, the largest missing class. The `quiet` fact denies real threats in two positions, with a third just under the bar, and needs a fix.
