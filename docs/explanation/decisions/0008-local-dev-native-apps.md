---
status: accepted
date: 2026-10-19
decision-makers: Shrish
---

# Run only Postgres and Valkey in Docker for daily work

## Context and problem statement

The main developer works on Windows. Docker bind mounts from Windows drives are slow and miss file change events, so hot reload fails inside containers. The deploy target still runs everything in containers.

## Considered options

1. Run all services in Docker for daily work
2. Run Postgres and Valkey in Docker, and run api, worker and web natively, with a Compose profile that runs everything for a parity check

## Decision outcome

Chosen option: "data stores in Docker, apps native, `full` profile for parity", because hot reload works and the built images are still tested.

### Consequences

- Good: fast reload for api and web.
- Run `docker compose --profile full up -d --build` before you merge a change to Compose or a Dockerfile.
- Services bind to 127.0.0.1, because `localhost` is slow on Windows.

## More information

- `README.md`, "Run locally"
