# Plan: G11, engine cache

- Status: built 2026-12-17. PR open, waits for review.
- Row: G11 in `plans/phase-g-h-rows.md`. Deps: none.
- Branch: `feat/engine-cache` from main.
- Date: 2026-12-17

## Goal
- Keep engine results in IndexedDB, keyed by the position and the search limits.
- A repeat position skips the search. A returning guest's report reuses the cached lines.
- Design is on hold. No screen change.
- Done means: a second guest report with the same games runs no engine search. Unit tests cover the key and the lookup rules.

## What exists
- `web/lib/engine/pool.ts`: `analyzeGames` runs every search through `Engine.analyze(fen, limit, multiPv, searchMoves?)`.
- `web/lib/engine/worker-engine.ts`: `startEngine` starts one Stockfish worker. The worker file stays separate (GPL, ADR 0004).
- `web/lib/engine/engine.json`: the pinned engine files and their SHA-256 hashes.
- `web/lib/report/run-report.ts`: the guest report. `web/app/report/report-client.tsx` passes `createEngine`.
- `web/lib/report/store.ts`: the `premove` IndexedDB database, version 2, stores `reports` and `guest`. `deleteDeviceData` deletes it all.
- The guest report uploads nothing. The signed-in upload (`run-pending.ts`) sends shallow lines at a fixed limit (`upload-body.ts`).
- No `fake-indexeddb` in the repo. jsdom has no IndexedDB.

## Rules (pure, `web/lib/engine/cache.ts`)
- Key: `v1|<engine id>|<FEN without the fullmove number>|pv<MultiPV>|<nodes or depth>`.
  - Engine id: the engine file name plus the first 12 hex digits of the WASM hash in `engine.json`.
  - The FEN keeps the halfmove clock. Stockfish scales its eval by the 50-move counter.
  - `v1` is the record shape. A new shape or a parser change bumps it.
- A record holds one result per limit value: `{ limit, lines }`, at most 4.
- Lookup for a request at limit `n`:
  1. The result at exactly `n`.
  2. Else the smallest cached result above `n`. A deeper search answers a shallower request.
  3. Else a miss.
- Exact first keeps a returning report equal to the first one. Two-pass then sees the same shallow drop.
- Nodes and depth never answer each other. MultiPV must match. A MultiPV 2 search spends its nodes on two lines.
- A search with `searchMoves` (the coach's forbid probe) skips the cache.
- A hit returns `ms: 0`.

## Wrapper
- `cachedEngine(engine, store)` returns an `Engine`. A miss runs the search, then stores the result.
- A store failure never fails the search.
- The worker still starts before the first search. A lazy start would turn a failed engine load into a report with every move failed, not `engine-failed`.

## Storage (`web/lib/engine/cache-store.ts`)
- A separate database `premove-engine`, version 1, store `results` keyed by `key`.
- Not a new store in `premove`. The e2e seeds open `premove` at version 2, and a version 3 app would make them fail.
- Each record has `usedAt` (ms). An index on it orders eviction.
- A hit writes a new `usedAt`, without waiting.
- Cap: 10,000 records. One report of 50 games makes about 3,000. A record is under 2 KB, so the cap stays near 20 MB.
- Eviction: `openEngineCache` runs once per report. Over the cap, it deletes the least recently used records down to 9,000.
- Engine change: a new engine hash makes new keys. Old records stop matching and age out by eviction.
- No IndexedDB (private windows), a failed open or a failed write: no cache. `openEngineCache` returns undefined, and the report runs as before.
- `deleteDeviceData` also deletes `premove-engine`, without waiting for it.

## Scope of use
- Only the guest report uses the cache in this row.
- The signed-in upload keeps fresh searches. ADR 0014 fixes its lines at the shallow limit, and a deeper hit would break that.
- The session engine and the lab pages stay as they are.

## Files
- New: `web/lib/engine/cache.ts`, `web/lib/engine/cache.test.ts`, `web/lib/engine/cache-store.ts`.
- Changed: `web/lib/report/store.ts` (`ENGINE_DB_NAME`, delete it with the device data), `web/lib/report/store.test.ts`, `web/app/report/report-client.tsx` (wrap `createEngine`), `web/lib/report/run-report.test.ts` (returning guest test).
- Docs: this plan, the G11 row, `ARCHITECTURE.md` (engine row), `docs/product/design-notes.md`, `docs/process/session-log.md`.
- About 300 changed lines.

## Tests (first)
- `cache.test.ts`, with an in-memory store behind the same interface:
  - The key drops the fullmove number and keeps the halfmove clock.
  - The key differs by engine id, MultiPV and limit kind.
  - Lookup: exact first, then the smallest deeper, never a shallower one, never across kinds.
  - Adding a result keeps at most 4 limits.
  - The wrapper: a second equal search skips the engine. A deeper request searches again. `searchMoves` always searches. A failing store still returns the search.
- `run-report.test.ts`: a returning guest. The second run with the same store makes no engine call and gives the same report.

## Checks
- `npm run typecheck -w web`: no errors. Run with the main checkout's binaries.
- `npm run lint -w web`: no errors.
- `npm run format:check -w web`: clean.
- `vitest run lib/engine lib/report --pool=threads --maxWorkers=1`: all pass.
- CI runs `next build` and Playwright.

## Dependencies
- None. The plain IndexedDB API with the existing `openDb` and `request` helpers.

## Decisions for Shrish
- None open. Cap 10,000 records is a guess from one report size. Raise it if reports grow past 50 games.

## Self-review (docs/process/review-checklist.md)
1. Scope: G11 only. Pass.
2. Fixed decisions: the engine stays in the browser and in its own worker file. No server change. Pass.
3. Dependencies: none. Pass.
4. License: the cache stores UCI output only. No Stockfish code. Pass.
5. Security: no secrets, no endpoint, device storage only. Pass.
6. Tests: named above, key and lookup tests first. Pass.
7. Done means: each check has a command and a result. Pass.
8. Size: about 300 lines. Pass.
9. No speculative code: one store, one wrapper, one caller. No option for other callers. Pass.
10. Plain language: yes. No open decision. Pass.
11. Docs: named above. Pass.
