# F8: production deploy (F8a builds and tests in CI, F8b runbook and go-live)

- Status: F8a done (step 14, PR #143). F8b not started
- Session: F8 (Phase F, `docs/product/phase-f-decisions.md` row F8)
- Task: F8a: production Compose override, VM size presets, deploy and rollback scripts, CI test of the prod stack. F8b: runbook, docs and the first real deploy.
- Branch: `feat/deploy` (F8a). `feat/deploy-runbook` (F8b, from main after F8a merges. No stacking).
- Date: 2026-12-06

## Context
- PR #142 (F4) merged on 2026-12-06 at 06:34 UTC. Main is at 0aa11f3.
- Phase F decisions fixed: Next.js standalone on the VM (1), Always Free (2), Cloudflare Tunnel (3), a deploy script on the VM, no CI deploys (4), domain premovechess.com (6).
- F5 left hooks for F8: `WEB_CONCURRENCY` in `api/Dockerfile`, `premove.config_check`, the Valkey password rule in `production_problems`, the `/api/auth/*` Cloudflare rule in `rate-limits.md`.
- Gaps found: the API image has no `api/migrations` or root `pyproject.toml`, so Alembic cannot run in a container. Compose passes only `DATABASE_URL` and `VALKEY_URL` to the app containers. Valkey has no password. Every service publishes a host port.
- F8 row: `next/font/google` downloads Outfit and Manrope at build time. The VM build needs network to Google Fonts. A firewalled build fails at the font step.

## Goal
- F8a: one command on the VM (`tools/deploy/deploy.sh`) builds, checks config, migrates and restarts the prod stack. One command rolls back. CI runs both against the prod stack on arm64 with fake production values.
- F8b: a runbook Shrish follows once, then the app is reachable on the domain. Memory use is measured and recorded.
- The prod stack never runs on the laptop. Local checks are `docker compose config` and unit-free script checks only.

## Size presets (memory limits, MB)
`mem_limit` is a cap, not a reservation. Each preset sums under `SIZE_BUDGET_MB`, which leaves room for the OS and an image build.

| Service | 1g | 12g | 24g |
|---|---|---|---|
| postgres (shared_buffers / effective_cache_size) | 160 (32m / 96m) | 4096 (1g / 3g) | 8192 (2g / 6g) |
| valkey (maxmemory) | 48 (32mb) | 256 (192mb) | 512 (384mb) |
| api (`WEB_CONCURRENCY`) | 192 (1) | 1024 (2) | 1536 (2) |
| worker (`--workers`) | 192 (1) | 1024 (2) | 1536 (2) |
| scheduler | 80 | 128 | 128 |
| web | 160 | 1024 | 1024 |
| cloudflared | 48 | 128 | 128 |
| Sum / budget | 880 / 900 | 7680 / 10240 | 13056 / 21504 |

- Process counts stay at 2 for 12g and 24g. Always Free A1 gives 2 OCPUs since June 2026. The connection budget (45 of 100) stays valid. 1g uses 1 and 1 (25 connections).
- 12g holds about 20 % of RAM idle through Postgres shared buffers. F8b measures it against Oracle's idle rule.
- 1g needs a 2 GB swap file for the image build. CI tests 1g on arm64 only.

## Steps, F8a (in order, with file paths)
1. Branch `feat/deploy` from main.
2. `api/Dockerfile` final stage: `COPY pyproject.toml ./` and `COPY api/migrations api/migrations`. Alembic reads `[tool.alembic]` from `pyproject.toml` in `/app`. Comment: the deploy runs `alembic upgrade head` in this image.
3. `compose.prod.yaml` (new, override file merged after `compose.yaml`):
   - `x-prod` anchor: `restart: unless-stopped`, json-file logging with `max-size: 10m`, `max-file: 3`.
   - Every service: `mem_limit: ${<SERVICE>_MEM}` from the size preset. `ports: !reset []`, so nothing listens on the host. The tunnel reaches `web` over the Compose network.
   - `image: premove-api:${PREMOVE_TAG:-dev}` (and `premove-worker`, `premove-web`), so each deploy keeps tagged images and a rollback needs no rebuild.
   - api, worker, scheduler: `env_file: .env`, then `environment` sets `APP_ENV: production`, `DATABASE_URL` from `POSTGRES_*` at host `postgres`, and `VALKEY_URL: redis://:${VALKEY_PASSWORD}@valkey:6379/0`. api sets `WEB_CONCURRENCY: ${API_PROCS}`. worker sets `command` with `--workers ${WORKER_PROCS}`.
   - postgres: `command` with `-c shared_buffers`, `-c effective_cache_size`, `-c max_connections=100`. `shm_size: 256m`.
   - valkey: `command: valkey-server --requirepass ${VALKEY_PASSWORD:?} --maxmemory ${VALKEY_MAXMEMORY} --maxmemory-policy noeviction --appendonly yes`. Healthcheck gets `REDISCLI_AUTH`. `noeviction`, because evicting queued jobs loses work.
   - `cloudflared` (new service, `profiles: [tunnel]`): `cloudflare/cloudflared:<current release>` pinned by tag and digest. `command: tunnel --no-autoupdate run`, `TUNNEL_TOKEN: ${CLOUDFLARE_TUNNEL_TOKEN}`, depends on `web` healthy.
4. `tools/deploy/sizes/1g.env`, `12g.env`, `24g.env` (new): the table values plus `SIZE_BUDGET_MB`. Plain values, no secrets.
5. `tools/deploy/check_sizes.py` (new, stdlib only): for each preset, run `docker compose ... config --format json`. Fail when a service lacks `mem_limit` or `restart`, publishes a port, or the sum exceeds `SIZE_BUDGET_MB`. Print one line per preset.
6. `tools/deploy/deploy.sh [ref]` (new, bash, default ref `origin/main`). The body sits in `main() { ... }; main "$@"`, because `git checkout` rewrites the script while bash reads it. Steps:
   1. Refuse without `.env`, with tracked changes, or with a `DEPLOY_SIZE` outside 1g, 12g, 24g. Warn when `MemTotal` is below the preset.
   2. `git fetch origin` (skipped when `PREMOVE_NO_FETCH=1`, for CI), `git checkout --detach <ref>`. `PREMOVE_TAG` = short sha.
   3. Fonts preflight: `curl -sSfI https://fonts.googleapis.com` and `https://fonts.gstatic.com`. On failure print "The web build downloads fonts from Google. Allow egress to fonts.googleapis.com and fonts.gstatic.com" and exit 1.
   4. Build only when the three tagged images are missing.
   5. `compose run --rm --no-deps api python -m premove.config_check`. Exit on any failed field.
   6. `compose up -d --wait postgres valkey`, then `compose run --rm api alembic upgrade head` (skipped with `--no-migrate`).
   7. `compose up -d --no-deps --wait` for api, worker, scheduler, web, then cloudflared. Skip cloudflared with a warning while the token is `changeme`.
   8. Smoke from inside `web`: `/` answers 200, `/api/healthz` answers 200, `/api/docs` answers 404 (production hides docs).
   9. Append `<utc time> <sha> <size>` to `.deploy-history`. Remove `premove-*` images whose tag is not in the last 3 entries.
   - `compose` = `docker compose --env-file .env --env-file tools/deploy/sizes/$size.env -f compose.yaml -f compose.prod.yaml --profile full [--profile tunnel]`.
7. `tools/deploy/rollback.sh [sha]` (new): default sha is the second last `.deploy-history` entry. Runs `deploy.sh <sha> --no-migrate`. Old code cannot run `alembic upgrade head` against a newer revision, and migrations stay backward compatible for one release (Phase F decision).
8. `tools/deploy/ci-prod.env` (new): a full production `.env` with fake, low-entropy values (`APP_URL=https://ci.invalid`, `DEPLOY_SIZE=1g`, tunnel token `changeme`). It passes `config_check` and gitleaks. A header says it never goes to a real VM.
9. `.env.example`: a "Production deploy" block with `DEPLOY_SIZE=12g`, `VALKEY_PASSWORD=changeme`, `CLOUDFLARE_TUNNEL_TOKEN=changeme`. Comments name `tools/deploy/deploy.sh`. Local dev ignores all three.
10. `.gitignore`: `.deploy-history`. Mark both scripts executable with `git update-index --chmod=+x`.
11. `.github/scripts/ci-changes.sh`: add `compose\.prod\.yaml` and `tools/deploy/` to the `compose` pattern.
12. `.github/workflows/ci.yml`:
    - lint job: `shellcheck tools/deploy/*.sh .github/scripts/*.sh` (shellcheck ships on ubuntu-24.04 runners).
    - docker job, after the existing builds: `python3 tools/deploy/check_sizes.py`. Then `cp tools/deploy/ci-prod.env .env` and `PREMOVE_NO_FETCH=1 tools/deploy/deploy.sh HEAD` (1g). Then set `DEPLOY_SIZE=12g` and deploy again. Then `tools/deploy/rollback.sh`. `docker compose ... down -v` runs `if: always()`.
13. Docs in F8a: `docs/reference/environment.md` (three new variables, the prod Compose sets `WEB_CONCURRENCY`), `docs/reference/versions.md` (cloudflared pin, Apache-2.0), `ARCHITECTURE.md` (`compose.prod.yaml`, `tools/deploy/`).
14. Push `feat/deploy`, open the PR, confirm CI is green, run /handoff.

## Steps, F8b (planned in its own session from main after F8a merges)
1. `docs/how-to/deploy-to-production.md` (runbook): one-time setup, deploy, rollback, memory check, troubleshooting (fonts, tunnel down, config_check fields, out of memory).
2. `docs/product/architecture-stack-and-costs.md`: frontend line to "Next.js standalone on the VM behind Cloudflare Tunnel" (Decision 1). Hosting row adds cloudflared.
3. `docs/reference/rate-limits.md`: record the Cloudflare rule on `/api/auth/*` as set.
4. `docs/reference/connection-budget.md`: a line per preset.
5. After Shrish's first deploy: record `docker stats --no-stream` memory in `phase-f-decisions.md` (line 39 asks for it). Close the Oct 21 `WEB_CONCURRENCY` issue with the numbers.

## Manual steps Shrish does once (F8b runbook lists each with screens)
1. Oracle: create an Ampere A1 Flex VM, Ubuntu 24.04 aarch64, 2 OCPU and 12 GB, SSH key only. Ingress: SSH only. Keep default egress open (Google Fonts, GitHub, Docker Hub).
2. VM: install Docker Engine and the Compose plugin (2.24 or newer for `!reset`) from Docker's apt repo. Add a 2 GB swap file. Clone the repo (read-only deploy key if the repo is private).
3. Domain: buy premovechess.com after the trademark search (Decision 6). Add it to Cloudflare free. Switch the registrar's nameservers.
4. Cloudflare: create a tunnel in Zero Trust. Copy its token. Public hostname premovechess.com to `http://web:3000`. Add the `/api/auth/*` rate rule.
5. Google Cloud: add `https://premovechess.com/api/auth/google/callback` to the OAuth client.
6. VM `.env`: copy `.env.example`, then write real values once: `APP_ENV=production`, `APP_URL`, `COOKIE_SECURE=true`, `LICHESS_CLIENT_ID`, unique Postgres user and hex password, `VALKEY_PASSWORD` (hex), `CLOUDFLARE_TUNNEL_TOKEN`, Google id and secret, VAPID keys from `uv run python -m premove.push.keys` on the laptop, `DEPLOY_SIZE=12g`. Never paste values into chat.
7. Run `tools/deploy/deploy.sh`. Open the domain on a phone. Send Claude the `docker stats --no-stream` output.

## Files to create or change (F8a)
- New: `compose.prod.yaml`, `tools/deploy/deploy.sh`, `tools/deploy/rollback.sh`, `tools/deploy/check_sizes.py`, `tools/deploy/ci-prod.env`, `tools/deploy/sizes/{1g,12g,24g}.env`.
- Change: `api/Dockerfile`, `.env.example`, `.gitignore`, `.github/workflows/ci.yml`, `.github/scripts/ci-changes.sh`, `docs/reference/environment.md`, `docs/reference/versions.md`, `ARCHITECTURE.md`.
- Estimate: about 400 changed lines. Compose 115, deploy 110, rollback 30, check_sizes 45, presets 40, ci-prod.env 30, CI 30, the rest 30.

## Tests
- No chess logic, so no test-first unit tests. The checks are the CI steps below.
- `check_sizes.py` fails a preset with a missing limit, a published port or an over-budget sum. A local negative check: temporarily raise one preset value, see it fail, revert.
- CI docker job runs the real prod stack on arm64: deploy at 1g (tightest limits), redeploy at 12g, roll back. Each run passes `config_check`, migrations and the three smoke requests.

## Done means
- Laptop, no running stack: `docker compose --env-file .env.example --env-file tools/deploy/sizes/12g.env -f compose.yaml -f compose.prod.yaml --profile full --profile tunnel config --quiet` exits 0.
- Laptop: `python tools/deploy/check_sizes.py` prints three OK lines.
- Laptop: `docker compose up -d` (dev) still starts postgres and valkey without a password. Dev compose is unchanged.
- CI on `feat/deploy`: lint (shellcheck), docker (check_sizes, deploy 1g, deploy 12g, rollback), secrets all green.
- F8b exit (row F8): `https://premovechess.com` loads on a phone and `/api/healthz` answers 200.

## Docs
- F8a: `environment.md`, `versions.md`, `ARCHITECTURE.md`, comments in `compose.prod.yaml` and the scripts.
- F8b: the runbook, `architecture-stack-and-costs.md`, `rate-limits.md`, `connection-budget.md`, `phase-f-decisions.md` (F8 row result, memory numbers), issues log.

## Decisions for Shrish
1. Split. Recommended: F8a (code and CI, about 400 lines) and F8b (runbook, docs, first deploy). The runbook alone is about 150 lines, and the go-live needs your manual steps first.
2. Size presets. Recommended: 1g, 12g and 24g, with 12g as your default. Free A1 is 12 GB now. 24g covers a restored old limit or a paid VM. 1g is a fallback for a 1 GB VM or a small VPS, with swap and slow builds. Option: drop 1g. Why keep it: CI deploys at 1g, which proves the stack starts under tight limits.
3. App container settings. Recommended: `env_file: .env` passes every variable to api, worker and scheduler. Option: list each variable. Why not: every new setting would need a Compose edit, and these containers already hold the database password.
4. Tunnel setup. Recommended: a token tunnel managed in the Cloudflare dashboard. One secret, no config file in git. Option: a locally managed tunnel with a credentials file. Why not: one more file to copy to the VM and back up.
5. Repo access on the VM. If the repo is private, add a read-only deploy key. If public, clone over https. Tell me which.

## Risks and out of scope
- Valkey's password appears in `docker inspect` and the process list. Anyone who can read those already has root on the VM. Accepted.
- The VM build can fail without egress to Google Fonts. The fonts preflight fails first with a clear message.
- A rollback across a migration that breaks old code fails. The one-release backward-compatibility rule prevents it. Review each migration for it.
- Building on the VM uses memory while the old stack still serves. 12g has about 2.5 GB headroom. 1g needs swap.
- Out of scope: backups, Sentry, uptime checks, VM checks (F9). Uvicorn proxy headers and access-log query strings (F9 logging). Load test and real secrets review (F11). CI deploys (Decision 4).

## New dependencies, services or top-level folders
- `cloudflared` service: `cloudflare/cloudflared` image, Apache-2.0, pinned by tag and digest. Reason: Phase F Decision 3, an outbound tunnel with no inbound ports and free TLS. Nothing in the stack opens a public endpoint today.
- CI tools `shellcheck` (GPL-3.0, runner only, never shipped) and `python3` (runner): preinstalled on GitHub's ubuntu runners. No project dependency changes.
- No new top-level folder. `tools/deploy/` sits under `tools/`. `compose.prod.yaml` is a root file beside `compose.yaml`.

## Review (Cowork, 2026-12-06)

Verdict: F8a approved with 2 required changes. Build may start. F8b gets its own plan after F8a merges.

Checked: CI already runs a job on `ubuntu-24.04-arm`, so the arm64 prod test has a runner. The web app reads no `NEXT_PUBLIC_*` variable, so the image build needs no secrets.

### Decisions (recommended answers, for Shrish to confirm)
1. Split F8a and F8b. Yes.
2. Keep 1g, 12g and 24g, default 12g. Yes. 1g in CI proves the stack starts under tight limits.
3. `env_file: .env` for api, worker and scheduler. Yes. Note: the tunnel token then reaches those containers too. Accepted, same reason as the Valkey password risk.
4. Token tunnel from the dashboard. Yes.
5. The repo is private (anonymous GitHub pages answer 404). Use a read-only deploy key on the VM.

### Required changes
1. **Oracle idle reclaim.** Oracle reclaims an Always Free VM when CPU, network and memory all stay low for 7 days. A1 also checks memory. Shared buffers count only once touched. Add a runbook item for F8b: check the instance's utilisation in the Oracle console after week one. Do not add a keep-alive load. Record the risk in the issues log now.
2. **Source for the A1 numbers.** The plan says Always Free A1 is 2 OCPU and 12 GB since June 2026. Cite the Oracle page in `phase-f-decisions.md`, or mark it unverified. The presets do not depend on it, but the runbook does.

### Notes (not blocking)
- `noeviction` at 32mb on 1g: a full Valkey refuses writes. The F5 rate limit breaker then opens for 30 s. Fine for a fallback preset.
- A1 capacity in popular regions often shows "Out of host capacity". The runbook should say to retry or pick another availability domain.
- Stage named paths only. Commits carry Shrish's name only.
