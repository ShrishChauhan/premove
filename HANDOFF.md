# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-06
- Task: F8a, production Compose override, size presets, deploy and rollback scripts. Plan: `plans/phase-f-session-f8-lazy-babbage-of-4c70b666-d631-4d8e-a4a6-dce8c3bf60ae.md`.
- Branch: feat/deploy. PR #143 open, CI green at 0169f98 (run 47622066962).
- Status: F8a done. Waits for Cowork diff review and merge. F8b not started.

## Done
- `compose.prod.yaml`: `x-prod` restart and log limits, `mem_limit` from presets, `ports: !reset []`, tagged images, Valkey password and `noeviction`, `cloudflared` 2026.12.0 by digest (profile `tunnel`).
- `tools/deploy/sizes/{1g,12g,24g}.env`, `tools/deploy/check_sizes.py` (`check`, `main`).
- `tools/deploy/deploy.sh` (`main`, `fonts_preflight`, `smoke_test`, `prune_images`), `tools/deploy/rollback.sh`, `tools/deploy/ci-prod.env`.
- `api/Dockerfile` copies `pyproject.toml` and `api/migrations`. `.env.example`: `DEPLOY_SIZE`, `VALKEY_PASSWORD`, `CLOUDFLARE_TUNNEL_TOKEN`.
- CI: shellcheck in lint. Docker job deploys at 1g, redeploys at 12g, rolls back. `ci-changes.sh` adds `compose.prod.yaml` and `tools/deploy/`.
- `.pre-commit-config.yaml`: check-yaml skips `compose.prod.yaml` (`!reset` tag).
- Docs: `environment.md`, `versions.md`, `ARCHITECTURE.md`. A1 numbers marked unverified in `phase-f-decisions.md`.

## In progress (exact stopping point)
- None.

## Decisions made
- Decisions 1 to 4 as recommended. Decision 5: private repo, read-only deploy key (F8b runbook).
- Required changes 1 and 2 applied: idle reclaim and A1 source in the issues log.
- No domain hardcoded. CI uses `https://ci.invalid`.
- Rollback default: newest entry with a different commit. Fonts preflight runs only before a build.

## Open problems / failing tests
- No failing tests.
- Issues: docs/process/issues-log.md, 2026-12-06 F8, 7 lines.

## Tests
- Local: `check_sizes.py` three OK lines, negative check fails 1g at 1120 of 900 MB. shellcheck clean. Prod `config --quiet` at 12g exits 0.
- CI #143 green: deploy 1g, 12g and rollback each print "Production config OK" and the smoke lines `/ 200`, `/api/healthz 200`, `/api/docs 404`.
- CI #143 green again on 1b8655d: both deploys print the Alembic revision `fbe12e487962 (head)`. Rollback skips migrations.

## Next step (first thing the next session does)
1. Cowork reviews `git diff main...feat/deploy`.
2. Shrish merges #143 with tools/merge-pr.ps1. Then /pickup F8b (runbook from main on `feat/deploy-runbook`).
