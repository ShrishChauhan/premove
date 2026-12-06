# Phase F Decisions: Soft Launch

Written by Cowork on Dec 1, 2026. Status: decided by Shrish on Dec 1, 2026 (see Decisions). Scope: Phase F only. Phase F takes the built product to real users: a design pass, a production deploy on near-zero hosting, the hardening the issues log deferred, and a soft launch to friends and the BITS chess club.

## What Phase F delivers
- A styled landing page, report, setup, session and end screen, built to one design system.
- The app runs in production on the Oracle VM behind Cloudflare, with real secrets and a domain.
- Nightly backups to R2 with a tested restore. Error tracking, uptime alerts and basic usage metrics.
- Every deferred "before production" item in the issues log is closed or consciously accepted.
- Authorization tests for every endpoint and one load test against the deployed API.
- A privacy page, account deletion and an age rule for the soft launch.
- Exit test 1: a new user on a phone goes from landing to report to sign-in to a first session on the production domain, and gets a reminder the next day.
- Exit test 2: a restore from last night's backup into a fresh database passes the API test suite's smoke checks.

## Soft-launch cut line
- In: the D3 follow-up (done), D6 push (done), the coach gateway with the LLM off unless the eval gate passes, and everything in this document.
- In since Dec 5: Chess.com support with Google sign-in (Decision 9).
- Out until after the soft launch: position chat, concept cards, focus check-in, D7 recap, D8 capacity governor, the skill tree.
- The remaining Phase D rows continue in parallel only when they do not block a Phase F session.

## Technical decisions

### Frontend hosting
The architecture doc names Next.js on Cloudflare Workers through OpenNext. Two facts changed:
- Cloudflare's own guide now recommends vinext, its Vite-based rebuild of the Next.js API, for new apps. Its OpenNext guide is for maintaining existing apps.
- OpenNext marks `"use cache"` as experimental. The app uses Cache Components.

Options:
- A (recommended): run the Next.js standalone build on the Oracle VM in Docker, behind the Cloudflare proxy. The Dockerfile and `NEXT_OUTPUT=standalone` already exist and CI builds them. Cloudflare caches static assets, including the engine files.
- B: OpenNext on Workers. Adapter risk on Cache Components, and a 3 MiB gzipped Worker limit on the free plan.
- C: vinext. Version 1.0 shipped in 2026, but it reimplements Next.js, so behaviour can differ from what CI tests.

Why A: it ships the same build CI tests, with no adapter. Revisit B or C at stage 1, when the VM becomes a bottleneck. This changes a line in `architecture-stack-and-costs.md`, so Shrish decides.

### The VM
- Oracle Always Free gives 2 OCPUs and 12 GB on Ampere A1 since June 15, 2026. Unverified: Oracle's Always Free resources page answered 404 on 2026-12-06. The F8b runbook checks the limit in the Oracle console before the VM is sized. That fits Postgres, Valkey, the API, the worker, the scheduler and the web server.
- Oracle may reclaim an Always Free instance that stays idle for 7 days: CPU 95th percentile, network and memory all under 20 %. A small app can look idle.
- Decided: stay on Always Free. Oracle's upgrade docs accept only credit cards and place a 100-dollar hold, and Shrish has a RuPay debit card and UPI only.
- The idle rule needs CPU, network and memory all under 20 %. The full stack should hold more than 20 % of the 12 GB memory on its own. F8 measures memory after the deploy and records it.
- Revisit Pay As You Go if a credit card becomes available.
- Keep the stack portable: one Compose file and one restore script, so a move to a 5-dollar VPS takes an evening.
- Run one API process per core and recheck the connection budget (issues log, Oct 21).

### Network and TLS
- Recommended: a Cloudflare Tunnel (`cloudflared`) from the VM. No public inbound ports, free TLS at the edge, and the domain points at Cloudflare. It is a new service, so it needs approval in the F5 plan.
- Alternative: open ports 80 and 443 with Cloudflare origin certificates and a firewall that only admits Cloudflare's IP ranges.

### Deploy
- Recommended for the soft launch: a deploy script on the VM. It pulls `main`, builds the ARM images there, runs migrations, then restarts services one by one. No CI minutes, no registry.
- A GitHub Actions deploy waits until GitHub Education or more CI minutes are in place.
- Rollback: the script deploys a given commit. Migrations must stay backward compatible for one release.

### Data and backups
- Nightly `pg_dump` to R2, encrypted before upload, with 14 daily and 8 weekly copies. R2 gives 10 GB free.
- A monthly restore drill into a scratch database, as exit test 2 does once.
- Raw game lines stay in Postgres for the soft launch. The R2 game store waits for stage 1.

### Monitoring
- Sentry free for the web app and the API. Strip query strings and user data from events.
- An external uptime check on the home page and `/healthz`, with email alerts.
- A daily VM check of disk, memory and backup age, with an alert when one fails.
- Production logs at INFO. Drop query strings from access logs (issues log, Oct 22).

### Metrics
- PostHog free for the metrics the growth doc defines: activation (report and first session within 24 hours), D1 and D7 return, weekly learning-active users.
- Events carry an internal user id only, no username or email.
- No analytics events for users under 18 (see Privacy).

### Security hardening (from the issues log)
- `COOKIE_SECURE=true`, the `__Host-` cookie prefix, real `APP_URL` and `LICHESS_CLIENT_ID`.
- Hide `/docs`, `/redoc` and `/openapi.json` in production. Make `/healthz` cheap.
- Real values for every `.env.example` variable, written once. Unique Postgres credentials and a Valkey password.
- Real VAPID keys from `python -m premove.push.keys`. The Groq key only if the coach eval gate passes and Groq's terms allow it.
- Authorization tests: for every endpoint, user A cannot read or change user B's data.
- Rate limits reviewed per endpoint.
- The Lichess live check that D3 part 2 skipped runs once against production.

### Privacy and minors
- India's DPDP Rules were notified on 14 Nov 2025. Most obligations start 18 months later, around May 2027. They include consent notices, a consent withdrawal link, erasure after long inactivity, and verifiable parental consent for anyone under 18, with no behavioural tracking of children.
- Many chess players are under 18. A reported exemption for education-related processing has unclear conditions.
- Decided for the soft launch: an age checkbox before the first sign-in. It reads "I am 18 or older", starts unticked, and the Lichess sign-in button stays disabled until it is ticked. The API stores `age_confirmed_at` on the user. The landing page states the 18+ rule.
- A self-declared checkbox is not verification. It is enough for a soft launch aimed at college players. Design verifiable parental consent, and get a legal check, before opening to minors and before the 2027 deadline.
- The guest report and first session stay on the device and send nothing to the server, so they need no checkbox. The guest upload happens only after sign-in.
- Build now: a privacy page, account deletion with all user data, and a data export. The Chess.com email already promised that a player can delete their data.

### Design pass
- The C6b design work was paused. Phase F restarts it with `design-approach.md`: one design system first, 2 or 3 directions, Shrish picks one, then screens.
- Order: design system, then landing and report, then session and end screen, then setup, then motion and polish.
- Every UI PR runs the anti-slop checklist and the web interface guidelines review.
- Real content only: positions and numbers from real games.

### Working with Claude Design (researched Dec 1, 2026)
- Order: 2 or 3 directions on a canvas first, then Shrish picks one, then a Design System artifact locks it, then screens one at a time.
- First prompts are dense: goal, layout, content and audience in one paragraph, with fonts, colors and mood named. Vague prompts give generic drafts.
- Real content only: positions and numbers from the golden report fixture.
- Feedback in exact values ("24 px gap"). Inline comments for small changes, chat for structure, direct canvas edits for final touches, which cost no usage.
- Ask for empty, loading and error states, and for an accessibility and contrast review.
- Save or duplicate before a new direction. There is no version history yet.
- Name artboards clearly and write decisions as notes. Claude Code reads both at handoff.
- Usage comes from the same pool as all Claude work. Wireframes and direct edits are cheaper than regenerations. Link only `web/`, not the whole monorepo.
- Handoff: `/design` in Claude Code builds from the artboards. Re-sync the design system after it changes.
- Canvas for F1: "Premove Directions", three directions with two phone screens each (Dec 1).

### Load test
- One test from a separate machine against the deployed API, before the soft launch. Record p95 latency, requests per second, and which resource fills first (issues log, Oct 21).

## Session plan

| Session | Branch | Scope | Exit check |
|---|---|---|---|
| F1 | none (Cowork and Claude Design) | 2 or 3 directions on a canvas, Shrish picks one, then a Design System artifact | Shrish approves one direction and the design system |
| F2 | feat/design-landing-report (F2a), feat/design-report (F2b) | F2a: tokens, fonts, pieces, horizon, landing, sign-in, guest upload. F2b: the report page. Result: F2a merged as #138. F2b done on feat/design-report: report cards, static leak board, report screenshots at 390 px | Playwright passes, anti-slop review passes |
| F3 | feat/design-session (F3a), feat/design-session-end (F3b) | F3a: States tokens, session board, intro, play, refutation, concept card. F3b: end screen with `round(8 × solved ÷ total)` route squares lit (clamped to 1..7 unless none or all solved), push prompt, session messages, setup. Result: F3a done on feat/design-session. F3b done on feat/design-session-end. Account links keep `opacity-50` until the account restyle | Playwright passes, review passes |
| F4 | feat/design-motion | Motion, reduced motion, accessibility pass. Result: done on feat/design-motion. The horizon route fades in once (opacity only, off with reduced motion). Status lines are live regions. Focus ring and frame are separate layers. Report Cancel, kind label and site picker fixed. Page transitions stay open | Guidelines review passes |
| F5 | feat/prod-hardening | Cookie, docs, healthz, logs, processes per core, rate limits | Tests and a prod-config check pass |
| F6 | feat/privacy | Privacy page, account deletion, data export, the 18+ checkbox and `age_confirmed_at` | API tests cover deletion of every user table. Sign-in stays disabled until the box is ticked |
| F7 | feat/authz-tests | User A against user B for every endpoint | Every endpoint covered |
| F8 | feat/deploy | Compose prod profile, tunnel, deploy and rollback script, runbook. `next/font/google` downloads Outfit and Manrope at build time, so the build needs network to Google Fonts. A firewalled build fails at the font step | App reachable on the domain |
| F9 | feat/backups-monitoring | Encrypted nightly backup to R2, restore script, Sentry, uptime, VM checks. Backup retention stays within the 8-week window the privacy page states | Exit test 2 passes |
| F10 | feat/metrics | PostHog events for activation, D1, D7 and weekly learning-active users | Events visible for a test user. Update the privacy page before PostHog ships |
| CC1 | feat/google-signin, feat/google-signin-web | Google sign-in, accounts without Lichess (`chesscom-design.md` build order item 1) | A Google-only user gets no 500 on any signed-in route |
| CC2 | feat/chesscom-parse, feat/chesscom-link-api, feat/chesscom-import-web | Chess.com link and browser import, with the rating map (item 2) | A Chess.com user gets a session from their games |
| CC3 | to be planned | The guest report for Chess.com usernames (item 3) | Playwright passes for a Chess.com guest report |
| F11 | none | Load test, go-live checklist, real secrets, soft launch. Waits for CC1 to CC3. Manual login test before go-live: Lichess, Google, Chess.com link, export, delete, sign-out (build tools/dev-up.ps1 and a run-locally how-to first). | Exit test 1 passes |

Estimate: 14 sessions with CC1 to CC3, with F2 and F3 the least predictable. Each session plans first and follows the usual loop.

## Decisions (Shrish, Dec 1, 2026)
1. Frontend hosting: A, the Next.js standalone build on the VM behind Cloudflare. `architecture-stack-and-costs.md` changes its frontend line in the F8 docs.
2. Oracle account: stay on Always Free. No credit card is available. Backups and a portable Compose file are the safety net.
3. Network: Cloudflare Tunnel. F8 names `cloudflared` as a new service with its reason and license.
4. Deploy: a script on the VM. It saves CI minutes on deploys. CI still runs the tests on every PR.
5. Age rule: 18 and over for the soft launch, through the sign-in checkbox in Privacy and minors. F6 builds it.
6. Domain: buy premovechess.com after a trademark search.
7. Design tool: Claude Design (Shrish, Dec 1). An earlier Stitch run was not good enough. Claude Design now runs inside Claude as the Design and Design System artifact types. The standalone claude.ai/design site closes on Dec 14, 2026.
8. D7 recap: deferred to after the soft launch. The Cowork review lives in the D7 plan file (`plans/d7-transfer-check-and-polished-goblet-of-873e0de3-af05-4632-ac0c-3fe918da3a17.md`).
9. Chess.com (Shrish, Dec 5, 2026): Google is the second sign-in method. No username proof, and shared links are allowed. Build order items 1 to 3 ship before the soft launch, as sessions CC1 to CC3. Item 4 (both sites on one account) waits until after it. Fill in the Chess.com authentication form now. See `chesscom-design.md` section 10.

## Risks
- Oracle changed its free tier without notice once. Backups and a portable Compose file limit the damage.
- The design pass is the hardest part to estimate. Fix the design system before any screen.
- A single VM is a single point of failure. Accept for the soft launch. Stage 1 adds a second server.
- Free tiers (Cloudflare, Sentry, PostHog, Groq, GitHub) can change. Each has a fallback or can be switched off.
- DPDP: this document is not legal advice. Get a legal check before opening to minors.

## Sources
- OpenNext for Cloudflare: https://opennext.js.org/cloudflare
- Cloudflare OpenNext guide: https://developers.cloudflare.com/workers/framework-guides/web-apps/opennext/
- vinext 1.0: https://blog.cloudflare.com/vinext-nextjs-on-vite/
- Oracle Always Free resources: https://docs.oracle.com/en-us/iaas/Content/FreeTier/resourceref.htm
- Oracle free tier change (InfoQ): https://www.infoq.com/news/2026/07/oracle-cloud-free-tier-limits/
- DPDP Rules 2025 (India Briefing): https://www.india-briefing.com/news/dpdp-rules-2025-india-data-protection-law-compliance-40769.html
- DPDP and child data (ORF): https://www.orfonline.org/expert-speak/dpdp-rules-and-the-future-of-child-data-safety
- Get started with Claude Design: https://support.claude.com/en/articles/14604416-get-started-with-claude-design
- Claude Design design systems: https://support.claude.com/en/articles/14604397
- How the designer who built Claude Design uses it: https://claude.com/blog/how-the-product-designer-who-built-claude-design-uses-it-to-explore-ideas-before-building-them
