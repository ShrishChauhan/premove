# Premove (working name)

A habit-first chess trainer for players who won't sit through lessons: 10 minutes a day, built from your own Lichess games, with progress proven in your real games.

Source available for viewing. All rights reserved.

Status (Oct 2026): Phase C (instant report and documentation) is in progress. Phase B (foundations) is done: API, worker and web skeletons, schema v1, Docker Compose and CI. Name, domain and positioning are deferred until there is a working product.

## Quick start

1. `git clone https://github.com/ShrishChauhan/premove.git`, then `cd premove`.
2. `cp .env.example .env`. The placeholder values work locally.
3. Follow `docs/tutorials/getting-started.md` for the remaining steps: prerequisites, start the stack, run the tests.

## Folder layout

| Path | What it is |
|---|---|
| `api/` | FastAPI app (`premove`), Alembic migrations, API tests |
| `workers/` | Taskiq worker on Valkey (`premove_workers`) |
| `web/` | Next.js app, Vitest and Playwright tests |
| `packages/api-client/` | Generated TypeScript client for the API |
| `compose.yaml` | Postgres and Valkey for local dev. The `full` profile adds api, worker and web |
| `ARCHITECTURE.md` | Code map: main parts, data flow, invariants |
| `CONTRIBUTING.md` | Branch, test, commit and pull request rules |
| `docs/README.md` | Docs index: tutorials, how-to guides, reference, explanation, product, process |
| `CLAUDE.md` | Lean project memory that Claude Code loads each session (index + rules) |
| `HANDOFF.md` | Current state for the next session. Overwritten at the end of every session |
| `plans/` | Plan-mode plans, one per session, each with a Cowork review |
| `setup/plan-template.md` | Headings every plan uses |
| `setup/claude-commands/handoff.md`, `pickup.md` | Claude Code commands `/handoff` and `/pickup`. One-time step: copy both into `.claude/commands/` |
| `setup/claude-settings.json` | Source for the project's .claude/settings.json (permissions, attribution, plans folder) |
| `diagrams/*.excalidraw` | Editable diagrams (open at excalidraw.com via Open, or with the Excalidraw extension in VS Code) |
| `diagrams/previews/` | PNG and SVG previews of every diagram |
| `diagrams/source/` | Compact JSON sources the diagrams were generated from |
| `tools/excalidraw_convert.py` | Regenerates the `.excalidraw` files: `python tools/excalidraw_convert.py diagrams/source diagrams` |

## CI

CI runs only the jobs whose files changed. Main runs every job. The `ml` job type checks and tests `ml/` on small synthetic files. The `chess-core-py` job type checks and tests the Python port against the chess-core fixtures. The path rules are in `docs/how-to/add-a-ci-path-rule.md`.

## Diagrams

1. `01-user-journey`: discovery to month 2+, with KPIs per stage
2. `02-daily-session`: the 10-minute session and its branches
3. `03-hidden-plan-loop`: analysis, player model, planner, transfer check
4. `04-system-architecture`: v2, Lichess first, phase 1 hosting
5. `04b-scaling-capacity-failures`: scaling stages, capacity math, failure handling
6. `05-measurement-system`: user-facing and team-facing metrics
7. `06-monetization-roadmap`: free + ads, switch gate, freemium
8. `07-capacity-governor`: free tier, waitlist, spend gate
9. `08-coach-explanation`: Stockfish evals to checked coach text, built and planned stages as of 16 December 2026

## Key decisions at a glance

- Lichess only in phase 1; Chess.com later.
- Web (PWA) first, mobile app later on the same API.
- Stack: TypeScript + Next.js, Python + FastAPI, PostgreSQL, Valkey, Docker.
- Engines run in the browser where possible (Stockfish WASM, Maia-2 ONNX) to keep server cost near zero.
- Phase 1 hosting: Cloudflare free, R2, one Oracle Always Free VM. Only fixed cost: a domain.
- Grow only when demand is proven (waitlist + spend gate); otherwise it stays a zero-cost portfolio project.
- Own ML work: mistake theme classifier, expected think-time model, blunder-risk model, grounded-coach evaluation.

## How it was built

One developer built Premove. AI coding assistants helped during development.

## Open decisions

See the end of `docs/product/design-notes.md`.
