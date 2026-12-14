# Architecture, Stack, Licenses and Costs

See diagrams 04 (architecture) and 04b (scaling, capacity, failures).

## Architecture principles
- **Push engine compute to the client.** Stockfish WASM and Maia-2 (ONNX Runtime Web) run in the browser: interactive analysis costs nothing per user.
- **Stateless API servers** behind a load balancer; scale horizontally.
- **Modular monolith first** (FastAPI modules: auth, import, profile, planner, sessions, coach). Split a module out only when it needs separate scaling. No microservices or Kafka at the start.
- **Async heavy work:** job queue (Valkey first, managed queue later) + workers that autoscale on queue depth; onboarding jobs get priority; jobs idempotent (job id = game id).
- **Caching:** CDN (static app, item bank), Valkey (sessions, rate limits, today's built session with a one-day TTL), eval cache keyed by EPD, filled on demand (the Lichess eval DB, 416M positions, CC0, is too large to import on the free VM), LLM explanation cache keyed by the position, the move and the facts (30-day TTL).
- **Data:** Postgres primary (users, games, move analysis, attempts, skills, plans), read replicas later, partition attempts/moves by month later; object storage for raw PGNs and engine files; analytics events to a warehouse later.
- **Build on demand:** today's session is built on first open and cached. A job prewarms it about 30 minutes before the user's reminder. New inputs mark an unstarted session stale. No overnight batch (coach-and-scale-design.md, section 5.2).
- **Lichess import:** ndjson streaming (roughly 25-60 games/s depending on auth), gzip, incremental via `since`, shared per-provider rate limiter, backoff on 429 + Retry-After. Public games need no token; Lichess OAuth used for sign-in (proves account ownership).
- **Chess.com (phase 2):** serial requests are unlimited but parallel ones may get 429; apps that access user data or are commercial should contact Chess.com first.

## Tech stack
| Layer | Choice |
|---|---|
| Frontend | TypeScript + Next.js (React, App Router), Tailwind CSS, shadcn/ui; SSG/ISR for SEO pages, client components for board and sessions |
| Animation | CSS + Tailwind for UI motion, React `<ViewTransition>` for page transitions, Motion for the hero and rich motion |
| Chess UI | chess.js (rules), react-chessboard (board) |
| In-browser engines | Stockfish WASM (`stockfish` 19.0.1 npm, lite single-threaded build, 1.9 MB) in a pool of Web Workers (ADR 0011); Maia-2 via ONNX Runtime Web |
| Backend | Python + FastAPI + Pydantic; SQLAlchemy + Alembic |
| Workers | Python + Taskiq on Valkey; python-chess + native Stockfish for batch analysis |
| Data | PostgreSQL, Valkey and R2 (S3-compatible object storage) |
| Auth | Lichess OAuth + email magic link |
| Ops | Docker, GitHub Actions, pytest, Playwright, Sentry, PostHog; typed API client generated from FastAPI's OpenAPI schema (openapi-typescript + openapi-fetch) |
| Tooling | Python 3.13 + uv workspace, Node 24 LTS + npm workspaces, ruff, mypy, eslint, prettier, pre-commit with gitleaks |
| Mobile later | React Native (Expo) on the same API |

Repo layout: one private repository with `web/`, `api/`, `workers/` and `packages/api-client/`. Phase B details: docs/product/phase-b-decisions.md.

Why this stack: React/TypeScript + Python/FastAPI + Postgres + Docker matches a large share of job postings; Python is required for chess analysis and ML; Next.js solves SEO (Google indexes server-rendered HTML in the first pass, client-rendered content only later).

## Phase 1 hosting (near zero cost)
| Need | Free option | Limit to watch |
|---|---|---|
| Frontend + SEO pages | Cloudflare free (Next.js via OpenNext) | 100k Worker requests/day; 3 MiB gzipped Worker size; static assets unlimited; commercial use allowed |
| Engine files, backups | Cloudflare R2 | 10 GB storage free, $0.015/GB-month after, free egress |
| API, workers, Postgres, Valkey | One Oracle Always Free ARM VM (Docker Compose) | 2 OCPU / 12 GB since June 2026 (Oracle cut limits without notice; keep backups and stay portable to a ~$5 VPS) |
| Errors, analytics | Sentry free, PostHog free | 5k errors/month, 1 user; 1M events/month |
| Email | Resend free + web push as main channel | 3,000 emails/month |
| Coach explanations | Templates from engine facts first. The coach gateway calls one OpenAI-compatible free tier, Groq by default. Daily budgets: 20 answers per user. For all users, 150,000 tokens and 900 requests. Answers cache in Valkey for 30 days | $0 on the free tier. Paid later: ~$0.001/session (Haiku 5.5 at $0.10 / $0.50 per M tokens) |
| CI | Private GitHub repo | 2,000 Actions minutes/month on GitHub Free; arm64 runners count against them. Branch protection on private repos needs GitHub Pro (free with the Student Developer Pack) |
| Domain | the only unavoidable cost | needed for AdSense |

## Scaling stages
- **Stage 0 (0-1k users):** one API + one worker on the free VM, engine mostly in the browser. Goal: product, not infra.
- **Stage 1 (1k-50k):** 2+ API servers behind a LB, autoscaled workers, Postgres read replica, CDN, eval and LLM caches, A/B tests.
- **Stage 2 (50k+):** partition big tables, analytics warehouse, split analysis + coach into services, client-assisted analysis (browser analyzes its own games, like Lichess fishnet), Chess.com partnership.

## Pending decision: server engine fallback (decide after F12)
- Status: open. Shrish decides once F12 has real-phone timing data (2026-12-09).
- Proposal: the browser engine stays the default. Daily session items are known ahead, so they are precomputed.
- A server lane on the Oracle VM serves only devices that fail the timing budget. The capacity governor rate-limits it. Results are cached by position.
- Heavy batch work, such as building test sets, stays on Kaggle.
- Lichess cloud eval does not replace it. G1b found it knows openings only: 1 of 174 positions after ply 20.
- Against a full cloud engine: cost grows with users, evening peaks need queues, chat needs a round trip, and the PWA loses offline use.

## Capacity math (estimates; benchmark before trusting)
- Instant report: 50 games, ~1,300 uncached moves x 10 ms = ~13 CPU-s (a few seconds on 4 cores; runs in the browser anyway).
- Deep profile: 200 games, ~5,000 uncached moves x 80 ms = ~7 CPU-min per new user. 1,000 signups/day = ~5 vCPUs busy.
- Daily sync: ~3 games/user/day; 100k daily users = ~10 vCPUs.
- LLM: ~5 calls/session x (1,500 in + 200 out tokens) = ~$0.001/session.

## Failure modes handled
- Traffic spike: CDN serves the app, queue absorbs analysis, report shows progress instead of failing.
- Lichess down or 429: backoff, retry, use cached games.
- LLM down: template explanation from engine facts.
- Worker crash: idempotent jobs, safe retries.
- Bad deploy: feature flags, rollback.

## License audit (not legal advice)
- **Permissive:** TypeScript (Apache-2.0), Python (PSF), Next.js, React, Tailwind, shadcn/ui, FastAPI, Pydantic, SQLAlchemy, Alembic, arq, ONNX Runtime, react-chessboard, pytest, Taskiq, Motion, openapi-typescript, gitleaks (MIT); chess.js (BSD-2); Celery (BSD-3); PostgreSQL (PostgreSQL License); Playwright, Docker Engine (Apache-2.0); Lichess databases (CC0).
- **GPL-3.0:** Stockfish (the `stockfish` npm package) and python-chess. Server-side use is not distribution, so the backend stays closed if we want. Shipping Stockfish WASM to browsers is distribution: keep it a separate worker file, include the license, link the exact source. A future mobile app bundling either needs a GPL plan.
- **Maia (`skill-tree-design.md` section 14):** Maia-1 is GPL-3.0. Maia-2 code is MIT. Maia-2 author Joseph Tang confirmed by email on Dec 1, 2026 that the released blitz and rapid checkpoints are MIT too. Commercial use, ONNX conversion and self-hosting are allowed. The only requirement: keep the copyright notice and the LICENSE text. A citation is welcome but not required. Maia-3 checkpoints are AGPL-3.0, so Premove uses Maia-2 only.
- **Lichess puzzles (CC0):** the puzzle database, themes included, is public domain. Free to use as labels.
- **Public annotation text (Shrish's decision, 2026-12-14):** comments in public Lichess studies and other openly posted annotated games belong to their authors. No licence passes those rights to Premove. Shrish accepts the risk and uses them for model training and labels only.
  - Fetch through the official Lichess API, one request at a time, within its rate limits.
  - Keep only derived labels (position, move and concept tag). Delete the comment text after tagging.
  - Never show or quote the text in the product. Never commit it to the public repo.
  - Paid or copyrighted collections (books, commercial databases) stay out.
  - Residual risk: a model trained on the text is a derived work. An author or Lichess may object. Then retrain without that source.
- **MATE dataset (checked 2026-12-14):** licence unconfirmed. Offline research only.
  - The Hugging Face card (OutFlankShu/MATE_DATASET) carries an "mit" tag. The repo has no LICENSE file.
  - The paper (arXiv 2411.06655) and the project site state no dataset licence. The site's CC BY-SA 4.0 covers the website only.
  - Sources: positions from Lichess games and puzzles, moves scored by Stockfish, strategy text from about 20 phrasings per group.
  - Shrish allowed the download for offline research only. The data stays out of anything shipped until the authors confirm a licence.
  - G6a (`plans/g6a-mate-quality.md`) then dropped MATE on quality grounds. The text is a rule template.
- **Check:** piece-set image licenses (some Lichess sets are non-commercial).
- **Avoid copying:** Lichess lila (AGPL), chessground (GPL).
- **Redis 8:** tri-licensed (AGPLv3/RSALv2/SSPL); fine for our own use; Valkey (BSD) avoids the question.
- **Lichess ToS:** personal or commercial use allowed within rate limits; do not imply affiliation.
- **Docker Desktop:** free for orgs under 250 employees and under $10M revenue.

## Cost traps and fixes
| Trap | Fix |
|---|---|
| Vercel Hobby is non-commercial (ads need Pro, $20/seat + usage; ~$0.15/GB overage; spend alerts don't stop billing) | Cloudflare for the frontend, or Vercel with engine files on R2 |
| Stockfish network files are tens of MB per new user | The lite build is 1.9 MB (ADR 0011). Serve it with long cache headers |
| Pay-per-command Redis + polling job queues bill even when idle | Fixed-size Valkey container or flat plan |
| Supabase free pauses after 7 days idle; Neon bills per awake CU-hour (~$77/month for an always-on 1 CU) | Self-host on the VM now; Supabase Pro ($25, spend cap) or small fixed Neon later |
| Railway bills past budget by default | Set usage limits |
| PostHog event growth | Track ~8 key events per session, cap replays |
| LLM usage growth | Hard monthly cap, per-user budget, explanation cache |

## Sources
- Phase B research sources: see docs/product/phase-b-decisions.md
- Lichess architecture: https://mintlify.wiki/lichess-org/lila/architecture
- Lichess API rate limits: https://mintlify.wiki/lichess-org/lila/api/rate-limits
- Chess.com Published-Data API: https://support.chess.com/en/articles/9650547-published-data-api
- stockfish-web: https://github.com/lichess-org/stockfish-web
- Maia-2 in the browser: https://lichess.org/@/HollowLeaf/blog/integrating-maia2-the-human-like-chess-engine-into-my-chess-application/zi3EhDn5
- Technical SEO for JS apps: https://blog.codercops.com/blog/technical-seo-javascript-apps-2026
- Cloudflare Workers pricing: https://developers.cloudflare.com/workers/platform/pricing/
- Cloudflare R2 pricing: https://developers.cloudflare.com/r2/pricing/
- Vercel pricing 2026: https://temps.sh/blog/vercel-pricing-2026-pro-plan-explained
- Supabase pricing: https://www.jetadmin.io/blog/supabase-pricing-2026-guide-to-plans-limits-and-real-world-costs/
- Neon plans: https://neon.com/faqs/postgres-services-free-to-production
- Upstash pricing: https://www.budgetforge.dev/tools/upstash-pricing-2026
- Oracle free tier cut: https://infoq.com/news/2026/07/oracle-cloud-free-tier-limits/
- Free hosting tiers compared: https://flaviocopes.com/hosting-free-tiers.md
- Claude API pricing: https://platform.claude.com/docs/en/about-claude/pricing
- Redis 8 licensing: https://www.phoronix.com/news/Redis-8.0-Goes-AGPLv3
- Lichess ToS: https://lichess.org/terms-of-service
