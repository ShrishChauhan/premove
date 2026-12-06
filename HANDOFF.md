# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-06
- Task: local test scripts and checklist. Plan: `plans/pasted-content-id-e724-pickup-wiggly-squirrel-of-4bcbd70d-becb-44fc-8678-acfa5ead5310.md`.
- Branch: feat/dev-scripts. PR #144 open. CI did not run: GitHub refused the jobs for an account billing problem.
- Status: build done. Waits for CI, Shrish's checks 3, 4, 6, 7, Cowork diff review and merge.

## Done
- `tools/dev-up.ps1`: gates for `.env`, Docker, RAM (exit < 2000 MB, warn < 3000 MB), desktop app, ports. Starts compose postgres/valkey, alembic, engine copy, api, worker, scheduler, web, optional fake-google. Switches `-Lan`, `-LanIp`, `-FakeGoogle`, `-AppUrl`. Logs and `pids.json` in `.dev/`.
- `tools/dev-down.ps1`: PID tree kill after a start-time check, stray node/python listeners on 3000/8000/8091, `docker compose stop`.
- `docs/how-to/test-locally.md`. `web/next.config.ts` dev origins add `10.*.*.*`, `172.*.*.*`, `*.trycloudflare.com`. `.gitignore` adds `.dev/`. Index lines in `docs/README.md`, `ARCHITECTURE.md`.

## In progress (exact stopping point)
- None. Code complete at 1a9cdbf.

## Decisions made
- Decisions 1 to 5 as recommended. Required change applied: default-route private IPv4 detection, `-LanIp`, 10/172 dev origins, campus and hotspot doc. Tunnel risk names `/api/docs` and `/api/jobs/ping`.

## Open problems / failing tests
- No failing tests. CI blocked by billing: fix in GitHub Billing and plans, then rerun run 47627106113.
- Issues: docs/process/issues-log.md, 2026-12-06 dev-scripts, 3 lines.

## Tests
- Check 1: parser, zero errors on both scripts. Prettier and eslint clean on `next.config.ts`.
- Check 2: Docker stopped, dev-up printed "Start Docker Desktop, then rerun." and exited 1. No `.dev/`.
- Check 5: full run hit the RAM gate (1673 MB). The port block alone refused a held port 3000 and exited 1.
- Check 8: no `.env` change, no `.dev/` files. LAN detection found 192.168.1.8.

## Next step (first thing the next session does)
1. Shrish fixes GitHub billing and reruns CI on #144.
2. Shrish, desktop app quit, Docker running, runs checks 3, 4, 6, 7 from the plan (start, healthz 200, dev-down, `-Lan` on the phone).
3. Cowork reviews `git diff main...feat/dev-scripts`. Shrish merges with tools/merge-pr.ps1. Then /pickup F8b.
