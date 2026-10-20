---
status: accepted
date: 2026-10-20
decision-makers: Shrish
---

# Use Taskiq with a Redis stream broker on Valkey for jobs

## Context and problem statement

The API must hand slow work (game import, analysis, nightly training session builds) to a worker. arq was the first choice, but arq 0.28.0 is in maintenance-only mode. A crashed worker must not lose a job.

## Considered options

1. arq
2. Taskiq with `ListQueueBroker`
3. Taskiq with `RedisStreamBroker`
4. Celery

## Decision outcome

Chosen option: "Taskiq with `RedisStreamBroker`", because Taskiq is async-first and active, and a stream broker redelivers a job that a worker took but never acknowledged.

### Consequences

- Good: jobs survive a worker crash.
- Good: tests use Taskiq's in-memory broker and need no Valkey.
- The API sends jobs by task name (`premove.jobs.names`) and never imports worker code.
- Bad: a redelivered job can run twice. Every job must be idempotent.

## More information

- `docs/product/phase-b-decisions.md`, "Worker queue"
