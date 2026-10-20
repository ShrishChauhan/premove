---
status: accepted
date: 2026-10-19
decision-makers: Shrish
---

# Use a modular monolith: Next.js, FastAPI, Postgres, Valkey

## Context and problem statement

One student builds Premove part-time, on free hosting. The product needs SEO pages, chess analysis in Python, an ML track and a job queue. The stack must also match common job postings, because the project is a portfolio piece.

## Considered options

1. Next.js web app, one FastAPI app with modules, one Taskiq worker, Postgres, Valkey
2. Microservices from the start
3. One full-stack TypeScript app with no Python

## Decision outcome

Chosen option: "Next.js, one FastAPI app with modules, one worker, Postgres, Valkey". It is the smallest setup that covers SEO, Python chess and ML tools, and background jobs.

### Consequences

- Good: one API to deploy, test and secure. Modules can split out later if one needs its own scaling.
- Good: Python gives python-chess and the ML libraries.
- Bad: two languages. The typed generated client (decision 0007) keeps them in step.

## More information

- `docs/product/architecture-stack-and-costs.md`
