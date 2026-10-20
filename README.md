# Premove (working name)

A habit-first chess trainer for players who won't sit through lessons: 10 minutes a day, built from your own Lichess games, with progress proven in your real games.

Status (Oct 2026): Phase B (foundations) is done: API, worker and web skeletons, schema v1, Docker Compose and CI. Name, domain and positioning are deferred until there is a working product.

## Folder layout

| Path | What it is |
|---|---|
| `docs/roadmap.md` | Order of work from validation to launch. Start here |
| `api/` | FastAPI app (`premove`), Alembic migrations, API tests |
| `workers/` | Taskiq worker on Valkey (`premove_workers`) |
| `web/` | Next.js app, Vitest and Playwright tests |
| `packages/api-client/` | Generated TypeScript client for the API |
| `compose.yaml` | Postgres and Valkey for local dev. The `full` profile adds api, worker and web |
| `docs/user-journey-walkthrough.md` | Screen-by-screen walkthrough for a new user |
| `docs/coaching-and-curriculum.md` | Session mechanics, Socratic layer, grounded explanations, time management, positional ideas, endgames, openings, skill taxonomy, concept library |
| `docs/ml-plan.md` | ML components, data, baselines, metrics, compute plan for this laptop, sequence, serving |
| `docs/architecture-stack-and-costs.md` | Architecture, tech stack, phase 1 hosting, scaling, capacity math, failure modes, license audit, cost traps |
| `docs/phase-b-decisions.md` | Phase B choices: tooling, schema v1, Docker Compose, CI |
| `docs/growth-retention-and-monetization.md` | Retention techniques with evidence, metrics, monetization roadmap, capacity governor and waitlist |
| `docs/research-and-competitors.md` | Competitor map, forum user problems, evidence on chess improvement |
| `docs/engineering-quality-and-risks.md` | AI-assisted coding risks and controls, testing, product and legal risks |
| `docs/branding-deferred.md` | Name, domain check, positioning (deferred until a working product) |
| `docs/token-efficiency.md` | Verified practices for saving tokens with Claude Code on this project |
| `HANDOFF.md` | Current state for the next session; overwritten at the end of every session |
| `docs/session-log.md` | One line per session, appended by /handoff |
| `setup/claude-commands/handoff.md`, `pickup.md` | Claude Code commands `/handoff` and `/pickup`. One-time step: copy both into `.claude/commands/` |
| `docs/kickoff-prompt.md` | Project instructions and first message for the new claude.ai Project |
| `docs/issues-log.md` | Issues Claude Code raises in sessions, for Cowork review |
| `setup/claude-settings.json` | Source for the project's .claude/settings.json (permissions, attribution, plans folder) |
| `plans/` | Plan-mode plans, one per session, each with a Cowork review |
| `docs/review-checklist.md` | Checklist Cowork uses to review plans and branch diffs |
| `setup/plan-template.md` | Headings every plan uses |
| `CLAUDE.md` | Lean project memory that Claude Code loads each session (index + rules) |
| `docs/design-notes.md` | Chronological log of every decision (the topic docs above are the organized version) |
| `diagrams/*.excalidraw` | Editable diagrams (open at excalidraw.com via Open, or with the Excalidraw extension in VS Code) |
| `diagrams/previews/` | PNG and SVG previews of every diagram |
| `diagrams/source/` | Compact JSON sources the diagrams were generated from |
| `tools/excalidraw_convert.py` | Regenerates the `.excalidraw` files: `python tools/excalidraw_convert.py diagrams/source diagrams` |

## Run locally

On Windows the default terminal is PowerShell. Every command below works in PowerShell and in Git Bash.

### Prerequisites

| Tool | Version | Check |
|---|---|---|
| Git | any recent | `git --version` |
| Docker Desktop | any recent, running | `docker compose version` |
| Node.js | 24 (see `.nvmrc`) | `node --version` |
| uv | 0.13 or newer. It installs Python 3.13 itself | `uv --version` |
| gitleaks | 8.30 or newer. The pre-commit hook calls it | `gitleaks version` |

### Start the stack

Run these from the repo root, in order.

1. `git clone https://github.com/ShrishChauhan/premove.git`, then `cd premove`.
2. `cp .env.example .env`. The placeholder values work locally.
3. `docker compose up -d` starts Postgres and Valkey. Wait until `docker compose ps` shows both `healthy`.
4. `uv sync` installs Python and the Python packages.
5. `uv run alembic upgrade head` creates the tables.
6. `npm ci` installs the JavaScript packages.
7. `uvx pre-commit install` adds the git hooks (gitleaks, ruff, file checks).
8. Start each process in its own terminal, from the repo root:
   - API: `uv run uvicorn premove.main:app --reload --host 127.0.0.1`
   - Worker: `uv run taskiq worker premove_workers.worker:broker --log-level INFO`
   - Web: `npm run dev -w @premove/web`
9. Open http://127.0.0.1:3000/status. It shows "API: ok, Postgres: up".

Use `127.0.0.1`, not `localhost`. On Windows `localhost` tries IPv6 first and each connection waits about 2 seconds.

### Run the tests

1. Once: `docker compose exec postgres createdb -U changeme premove_test`. Use your `POSTGRES_USER` if you changed it.
2. Python: `uv run pytest -q` and `uv run mypy`.
3. Web: `npm test -w @premove/web`.
4. Once: `npx playwright install chromium`.
5. End-to-end: `npm run build -w @premove/web`, then `npm run e2e -w @premove/web`. It reuses an API or web server already running on port 8000 or 3000.

### Full stack in Docker

`docker compose --profile full up -d --build` builds and starts api, worker and web too. `docker compose --profile full ps` shows all five services `healthy`. Stop it with `docker compose --profile full down`.

### CI

Pushes to `main` run every job. On other branches, `.github/scripts/ci-changes.sh` picks jobs from the branch diff against `main`:
- `api/`, `workers/`, Python config: python, web, e2e, docker.
- `web/`, `packages/`, npm config: web, e2e, docker.
- `compose.yaml`, `.dockerignore`, `.env.example`: docker.
- `secrets` and `lint` always run.

## Diagrams

1. `01-user-journey`: discovery to month 2+, with KPIs per stage
2. `02-daily-session`: the 10-minute session and its branches
3. `03-hidden-plan-loop`: analysis, player model, planner, transfer check
4. `04-system-architecture`: v2, Lichess first, phase 1 hosting
5. `04b-scaling-capacity-failures`: scaling stages, capacity math, failure handling
6. `05-measurement-system`: user-facing and team-facing metrics
7. `06-monetization-roadmap`: free + ads, switch gate, freemium
8. `07-capacity-governor`: free tier, waitlist, spend gate

## Key decisions at a glance

- Lichess only in phase 1; Chess.com later.
- Web (PWA) first, mobile app later on the same API.
- Stack: TypeScript + Next.js, Python + FastAPI, PostgreSQL, Valkey, Docker.
- Engines run in the browser where possible (Stockfish WASM, Maia-2 ONNX) to keep server cost near zero.
- Phase 1 hosting: Cloudflare free, R2, one Oracle Always Free VM. Only fixed cost: a domain.
- Grow only when demand is proven (waitlist + spend gate); otherwise it stays a zero-cost portfolio project.
- Own ML work: mistake theme classifier, expected think-time model, blunder-risk model, grounded-coach evaluation.

## Open decisions

See the end of `docs/design-notes.md`.
