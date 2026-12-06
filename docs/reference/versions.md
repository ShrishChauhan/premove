# Pinned versions

These versions stay fixed. Dependabot ignores major updates for them. A change needs a plan and a review.

| Tool | Pinned to | Set in | Why |
|---|---|---|---|
| Python | 3.13 | `.python-version`, `api/Dockerfile`, `workers/Dockerfile` | Docker images ignore minor and major updates |
| Node | 24 | `.nvmrc`, `package.json` engines, `web/Dockerfile` | Docker images ignore minor and major updates |
| TypeScript | 5.x | `web/package.json` | Major updates ignored |
| `@types/node` | Matches Node 24 | `web/package.json` | Major updates ignored |
| ESLint | 9 | `web/package.json` | `eslint-config-next` plugins do not declare ESLint 10 support |
| ruff | 0.17.1 | `pyproject.toml`, `.pre-commit-config.yaml` | One version for local runs and the hook |
| Vale | 3.22.0.0 | `.pre-commit-config.yaml` | Installed from PyPI in the hook env |
| `stockfish` | 19.0.1, exact | `web/package.json` | The engine files and ADR 0011 speed numbers depend on this build |
| `chess.js` | 1.4.0, exact | `packages/chess-core/package.json`, `web/package.json` | Rules, SAN and UCI. Web keeps its copy for the lab until C4 removes the lab |
| `typescript-eslint` | 8.x | `packages/*/package.json` | Same major as the copy in `eslint-config-next` |
| `cloudflare/cloudflared` | 2026.12.0, by tag and digest | `compose.prod.yaml` | Cloudflare Tunnel client (Apache-2.0). Update by hand with a new digest |
| `pywebpush` | 2.x, from 2.5 | `api/pyproject.toml` | Web push sender (MPL-2.0). `uv.lock` holds it with `py-vapid` 1.9.6 (MPL-2.0) and `http-ece` 1.2.1 (MIT) |

Ignore rules live in `.github/dependabot.yml`.
