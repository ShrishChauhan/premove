# Phase B Decisions: Schema v1, Tooling, Compose, CI

Research run on Oct 19, 2026. Scope: Phase B only. Each choice favors free tiers, low ops work and answers Shrish can defend in interviews.

## Worker queue: Taskiq (decided Oct 19)
- arq 0.28.0 (Apr 2026) says "arq is in maintenance only mode". It gets security fixes only, no new features.
- Decision: **Taskiq** with the `taskiq-redis` broker on Valkey. It is async-first, MIT, actively released (0.13.0, Sep 2026) and has a FastAPI integration.
- Fallback: SAQ (async, Redis or Postgres broker, built-in web UI). Celery stays the mature option, but it is sync-first.
- Tests use Taskiq's in-memory broker, so unit tests need no Valkey.
- Broker: `RedisStreamBroker` (decided Oct 20). It acknowledges each job and redelivers unacknowledged ones after a worker crash.

## Monorepo tooling
| Area | Choice | Why |
|---|---|---|
| Python | 3.13, pinned in `.python-version` | Supported by FastAPI, python-chess and Taskiq. 3.14 is newer but some libraries lag |
| Python packages | uv workspace: `api/` and `workers/` as members, one `uv.lock` | One lockfile. Workers import `premove.db` from `api/` without publishing a package |
| Node | 24 LTS, pinned in `.nvmrc` | Current LTS line |
| JS packages | npm workspaces: `web/`, `packages/api-client/` | Two packages do not need pnpm or Turborepo. CLAUDE.md already uses npm |
| API client | openapi-typescript + openapi-fetch | Types only plus a small fetch wrapper. Keeps the Cloudflare Worker bundle small. CI fails when the client differs from the API schema |
| Lint and format | ruff (Python), eslint + prettier (TS) | Standard, fast |
| Type checks | mypy with the Pydantic plugin, `tsc --noEmit` | Matches the quality doc. Astral's ty is still beta |
| Tests | pytest + the anyio plugin (ships with Starlette), Vitest, Playwright (one smoke test) | anyio needs no extra dependency (decided Oct 20) |
| Git hooks | pre-commit with gitleaks, ruff, ruff-format, file hygiene | gitleaks blocks keys before they enter history. CI runs gitleaks again |

## Docker Compose (local dev and the Oracle VM)
- Services: `postgres` (postgres:18), `valkey` (valkey/valkey:9), `api`, `worker`, `web`.
- Every service has a healthcheck. `api` and `worker` start only after Postgres and Valkey are healthy.
- Named volumes for Postgres and Valkey data. Config comes from `.env`. `.env.example` holds placeholders.
- All images run on arm64. The Oracle VM is ARM, and the official postgres and valkey images ship arm64 builds.
- Postgres 18 images store data under `/var/lib/postgresql`, not `/var/lib/postgresql/data`. The `pgdata` volume mounts there (decided Oct 20).
- `web` joins the `full` profile in Session 6b, with the web Dockerfile. Until then `full` runs four services (decided Oct 20).

## Local development on Windows
- The repo lives on `E:\Projects\PremoveChess`, a Windows drive. Docker bind mounts from Windows drives are slow and miss file change events.
- Daily dev: Docker runs only `postgres` and `valkey`. `api`, `worker` and `web` run natively with uv and npm, so hot reload works.
- Parity check: `docker compose --profile full up --build` runs all services from built images. Run it before merging Compose or Dockerfile changes.
- `.gitattributes` forces LF line endings, so shell scripts work inside Linux containers.

## CI (GitHub Actions, private repo)
- Budget: 2,000 free minutes per month on GitHub Free. Keep a full run under 5 minutes.
- Jobs: `python` (ruff, mypy, pytest with a postgres:18 service container), `web` (eslint, tsc, Vitest, build, client drift check), `e2e` (Playwright against the API with postgres:18 and valkey:9 service containers, added Oct 21), `secrets` (gitleaks), `docker` (build api, worker and web images on `ubuntu-24.04-arm`).
- Arm64 hosted runners work in private repos since Jan 2026 and count against the free minutes.
- Path filters run only the jobs whose folders changed. `.github/scripts/ci-changes.sh` reads the branch diff against main (decided Oct 21):
  - `api/`, `workers/`, Python config: python, web, e2e, docker. The web job checks the API client against the API schema.
  - `web/`, `packages/`, npm config: web, e2e, docker. `compose.yaml`, `.dockerignore`, `.env.example`: docker.
  - `secrets` and `lint` always run. Pushes to main and manual runs run every job.
- Cache uv, npm and the Next.js build cache. Cancel superseded runs.
- Every `uses:` is pinned to a full commit SHA with a version comment. A moved tag cannot run new code in CI.
- Dependabot (`.github/dependabot.yml`): Actions, npm, uv and Dockerfiles. Monthly, grouped, 7-day cooldown. Shrish turns on alerts and security updates in repo settings after merge.
- Branch rule: main only accepts merges with green CI.
- GitHub Free does not enforce branch protection on private repos. GitHub Pro does. The GitHub Student Developer Pack gives Pro free to verified students. Until then, the rule is a habit, not a lock.

## Postgres schema v1
Rules:
- Primary keys: `uuid DEFAULT uuidv7()` (native in Postgres 18). The IDs are time-ordered, so inserts stay index-friendly. They are not guessable, which helps the "user A cannot read user B" rule.
- All times are `timestamptz`. Status fields are `text` with `CHECK` constraints, not Postgres enums, so migrations stay simple.
- No partitioning in v1. Partition `attempts` and `move_analysis` by month later (Stage 2).
- Store no Lichess OAuth token in v1. Public games need no token, and sign-in only proves ownership.

| Table | Key columns | Notes |
|---|---|---|
| users | id, email (nullable), display_name, timezone, created_at | Minimal personal data |
| auth_tokens | id, email, token_hash, purpose, expires_at, used_at | Magic links. Store a hash, never the raw token |
| linked_accounts | id, user_id, provider, provider_user_id, username, last_synced_at | Unique (provider, provider_user_id). `last_synced_at` drives the incremental `since` import |
| games | id, linked_account_id, provider_game_id, played_at, speed, color, result, game_key | Unique (linked_account_id, provider_game_id) makes imports idempotent. Two of our users can share one game, so each gets a row (decided Oct 20). The raw export line lives in `game_exports` until deploy, then R2, keyed by `game_key` (D3 part 1, Nov 23). `color` and `result` (win, loss, draw) are from the account owner's view (decided Oct 20) |
| move_analysis | game_id, ply, epd, move_uci, eval_cp, mate, best_move_uci, clock_ms, think_ms, classification, tags | Primary key (game_id, ply). The eval is after the move, from White's view. A mating move stores `mate = 0` (decided Oct 20) |
| eval_cache | epd, depth, eval_cp, mate, best_move_uci, source | Key: EPD (FEN without move counters), the same key as the Lichess eval DB. Filled on demand. The full 416M-position DB is too large for the free VM |
| items | id, source, epd, solution_uci, themes, origin_game_id | Positions from the user's games or the Lichess puzzle DB. `solution_uci` is a `text[]` of UCI moves (decided Oct 20) |
| sessions | id, user_id, plan_id, scheduled_for, status, item_ids, completed_at | One daily session. Precomputed overnight. Unique (user_id, scheduled_for). `plan_id` is nullable and set to NULL when its plan is deleted. `item_ids` is a `uuid[]` (decided Oct 20) |
| attempts | id, user_id, session_id, item_id, correct, hints_used, time_ms, created_at | Input for skill mastery and the ML models. Composite FK (session_id, user_id) to sessions, so the user always matches the session (decided Oct 20) |
| skill_mastery | user_id, skill_key, score, attempt_count, updated_at | Primary key (user_id, skill_key). `score` runs 0 to 1. `skill_key` is snake case |
| plans | id, user_id, week_start, focus_skills, focus_cue | The weekly hidden plan. Unique (user_id, week_start). `week_start` is a Monday |
| events | id, user_id, name, props (jsonb), created_at | Product analytics. About 8 key events per session. Needs a user. PostHog covers pre-signup events |

Deferred to Phase D: waitlist and capacity governor tables.

## Frontend animation (decided Oct 19)
Use the smallest tool that does each job.
| Layer | Tool | Size | Use |
|---|---|---|---|
| UI motion | CSS + Tailwind (`tw-animate-css` with shadcn) | 0 KB | Hovers, buttons, fades, dropdowns, toasts |
| Page transitions | React `<ViewTransition>` | 0 KB | Route slides and crossfades. Built into Next.js 16 App Router. Unsupported browsers skip the animation |
| Hero and rich motion | Motion (MIT) | ~3-22 KB | Animated hero, scroll reveals, report cards, streak effects |
| Chess moves | react-chessboard | in the stack | Piece animation. Confirm options in Phase C |

Rules:
- The hero headline and call to action render on the server and appear first. Animation starts after.
- Respect `prefers-reduced-motion`: no positional motion when the user asks for less.
- Motion runs only in client components.
- Not now: GSAP (proprietary, Webflow can revoke the license), Rive (~200 KB runtime), Lottie (only with designer artwork).
- Hero idea: a board that loops a real blunder and its fix next to the headline.

## Session plan (Phase B)
One task per Claude Code session, on branch `feat/<task>`. Each session ends with /handoff.
| # | Branch | Task | Done means |
|---|---|---|---|
| 0 | none | Shrish installs tools and sets up accounts (no Claude) | `git`, `docker`, `node`, `uv`, `gh`, `claude` all print versions. Private repo exists. Commands copied to `.claude/commands/` |
| 1 | feat/repo-skeleton | git init, folders, `.gitignore`, `.gitattributes`, `.editorconfig`, `.env.example`, version pins, uv and npm workspaces, pre-commit (gitleaks, ruff), first CI workflow (gitleaks, lint) | `pre-commit run --all-files` passes. A fake key in a test commit is blocked. CI is green on the first push |
| 2 | feat/api-skeleton | FastAPI app, settings, module folders, `/healthz`, deny-by-default auth dependency, pytest, mypy | `pytest -q` passes. A protected route returns 401 without a token. `/healthz` returns 503 when Postgres is down |
| 3 | feat/worker-skeleton | Taskiq broker on Valkey, `ping` task, API endpoint that enqueues it | Test with the in-memory broker passes. Against local Valkey, the worker runs `ping` from the API |
| 4 | feat/compose | `compose.yaml` (deps by default, `full` profile), Dockerfiles for api and worker, CI arm64 image build | `docker compose up -d` gets Postgres and Valkey healthy. The `full` profile gets all services healthy. CI builds arm64 images |
| 5a | feat/schema-v1-accounts | SQLAlchemy and Alembic setup, CI Postgres service, `users`, `auth_tokens`, `linked_accounts`, constraint tests first, `docs/reference/schema-v1.md` | Upgrade and downgrade run clean in CI. Constraint tests pass |
| 5b | feat/schema-v1-games | `games`, `move_analysis`, `eval_cache`, `items` with constraint tests | Same as 5a |
| 5c | feat/schema-v1-training | `plans`, `sessions`, `attempts`, `skill_mastery`, `events` with constraint tests | Same as 5a |
| 6a | feat/web-skeleton | Next.js 16, TS strict, Tailwind, shadcn init, eslint, prettier, Vitest, CI `web` job | `npm run build` passes. CI `web` job green |
| 6b | feat/web-api-client | OpenAPI export, generated API client, page that shows `/healthz`, one Playwright test, web Dockerfile, `web` in the `full` profile | CI fails on client drift. Playwright smoke test passes |
| 7 | feat/phase-b-exit | CI path filters and caching, Dependabot, README "run locally" steps, fresh-clone test | A fresh clone reaches a running stack by following the README alone. CI run under 5 minutes |

## Risks found
- **Cloudflare Worker size:** OpenNext supports Next.js 16 (App Router, SSR, ISR, middleware), but the free plan caps a Worker at 3 MiB gzipped. Keep server code small. If the app outgrows the cap, render the app shell statically and run SSR only for SEO pages.
- **Eval cache seeding:** "seeded from the Lichess eval DB" becomes "filled on demand" until the DB is filtered to positions our users reach.

## Sources
- arq on PyPI: https://pypi.org/project/arq
- Taskiq on PyPI: https://pypi.org/project/taskiq
- SAQ on PyPI: https://pypi.org/project/saq
- UUIDv7 in Postgres 18: https://thenile.dev/blog/uuidv7
- uv workspaces: https://pydevtools.com/handbook/how-to/how-to-set-up-a-python-monorepo-with-uv-workspaces/
- OpenAPI client comparison: https://www.pkgpulse.com/guides/orval-vs-openapi-typescript-vs-kubb-openapi-client-2026
- OpenNext Cloudflare: https://opennext.js.org/cloudflare
- Arm64 runners in private repos: https://github.blog/changelog/2026-01-29-arm64-standard-runners-are-now-available-in-private-repositories
- Actions pricing 2026: https://cicdcost.com/github-actions-pricing-changes-2026
- ty beta status: https://pydevtools.com/blog/ty-beta/
- Valkey downloads: https://valkey.io/download/
- Protected branches by plan: https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches
- Docker on WSL best practices: https://docs.docker.com/desktop/features/wsl/best-practices/
- Next.js view transitions: https://nextjs.org/docs/app/guides/view-transitions
- GSAP vs Motion (Motion's own page): https://motion.dev/docs/gsap-vs-motion
- GSAP license: https://gsap.com/community/standard-license/
- Lottie vs Rive vs CSS: https://www.pkgpulse.com/guides/lottie-vs-rive-vs-css-animations-web-animation-formats-2026
