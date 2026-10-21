---
status: accepted
date: 2026-10-18
decision-makers: Shrish
---

# Run chess engines in the browser

## Context and problem statement

The instant report analyzes about 50 games per visitor. On the free server, this would cost several CPU seconds per visitor and would not survive a traffic spike. Modern browsers run WebAssembly engines fast.

## Considered options

1. Analyze on the server with native Stockfish
2. Analyze in the browser with Stockfish compiled to WebAssembly, in Web Workers

## Decision outcome

Chosen option: "Analyze in the browser", because analysis then costs the server nothing per visitor and scales with the number of visitors.

### Consequences

- Good: zero server cost for the instant report.
- Bad: slow phones analyze slowly. The report shows progress and partial results.
- Bad: engine files are several MB. Serve them with long cache headers.
- Stockfish is GPL. It ships as separate files and talks to our code only through UCI messages.
- The engine is the source of truth. Explanations state only engine facts.
- Session C2 picks the engine package. Its result becomes a new record.

## More information

- `docs/product/phase-c-decisions.md`, "Engine"
- [ADR 0011](0011-stockfish-lite-single-engine.md): the engine package, build and search limit that Session C2 chose
