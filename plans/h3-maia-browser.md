# Plan: H3, Maia-2 in the browser (part 1: export and parity)

- Status: part 1 merged (PR 239). Part 2 (laptop part) built 2026-12-17 on `feat/maia-worker`. Part 3 waits for phones.
- Session: H3 (Phase H), own worktree.
- Branch: `feat/maia-browser`
- Date: 2026-12-16

## Goal
- G12 and G8 need Maia-2 move odds on the device. H3 checks that a small ONNX file keeps Maia-2's choices and runs fast enough.
- Part 1 (this PR): export Maia-2 rapid to ONNX in fp32, fp16 and int8. Measure top-1 parity of fp16 and int8 against fp32 on 10,000 positions. Record file sizes, CPU timings and a laptop WASM timing.
- Part 2 (later, needs phones): phone timings, WebGPU, the web worker, the fallback and the kill switch.
- Done means for part 1: a model card section with sizes, parity per precision, timings, licences and the gate results.

## Licences (checked 2026-12-16)
- Maia-2 code: MIT (CSSLab, https://github.com/CSSLab/maia2, tag v0.11.0, LICENSE file).
- Maia-2 rapid weights: MIT, confirmed by the author by email on Dec 1 (`docs/product/architecture-stack-and-costs.md`). Keep the copyright notice and the LICENSE text beside the shipped file.
- onnxruntime-web 1.31.1: MIT (npm registry metadata). onnxruntime for Python: MIT.
- No GPL code. Stockfish takes no part in H3.

## Data (no new upload)
- The H4 dataset `premove-human-optimal-v1` is already on Kaggle.
- 4,000 mistakes from `h4-mistakes.parquet` with the players' own ratings.
- 6,000 positions from `h4-puzzles.parquet`. Their ratings cycle over the 11 Maia-2 rating bins for both sides, so every bin is covered.
- Total 10,000 positions. `--limit N` takes the first N.

## Method (`ml/src/premove_ml/maia_onnx.py`, new)
1. Kaggle loads Maia-2 rapid (maia2 0.11.0) and encodes each position with maia2's own `preprocessing`. The browser encoder is part 2.
2. Export: a wrapper returns the move logits and the value logit. Inputs: `boards` float32 [N, 18, 8, 8], `elo_self` and `elo_oppo` int64 [N]. Opset 17, dynamic batch. The TorchScript exporter first, the dynamo exporter if that fails.
3. fp16: `onnxruntime.transformers.float16` with float32 inputs and outputs kept. int8: `onnxruntime.quantization.quantize_dynamic`, int8 weights per channel.
4. Parity on all positions, batch 256, onnxruntime CPU:
   - ONNX fp32 against torch: the export check.
   - fp16 and int8 against ONNX fp32: top-1 legal move agreement with a 95% Wilson interval, top-3 set agreement, mean total variation of the legal-move odds, and the largest value difference.
5. Timing, one child process per precision, 1 thread, batch 1, 1,000 positions: session load time, p50 and p95 latency, peak memory.
6. Output folder `maia-onnx-v1`: the ONNX files, `report.json`, `manifest.json`, `vocab.json` (move list and rating bins) and `fixtures.json` (200 encoded positions with the fp32 top move, for the WASM check and the part 2 encoder tests). `fetch` places them under `ml/data/maia/`, which git ignores.
7. Laptop WASM timing: `ml/experiments/maia-wasm/time.mjs` runs onnxruntime-web 1.31.1 in Node 24. Node uses the same WASM build as the browser. It reads `fixtures.json`, times load and latency, and checks top-1 against fp32. onnxruntime-web installs in a scratch folder, not the repo. Free RAM is about 0.9 GB, so the run uses 200 positions and skips any model when free RAM is under 600 MB.

## Gates
Part 1 (set before the run):
- Export check: ONNX fp32 matches torch on 99.9% or more of top-1 moves.
- Parity: top-1 agreement of 99% or more against fp32 for each precision kept.
- A precision that fails is dropped. The smallest passing file is the part 2 candidate, else fp32.

## Change after the 200-position sample (Dec 16)
- int8 kept only 81.5% of top-1 moves. fp16 kept 100%.
- Two more int8 files join the full run, reported beside int8. The gates stay the same.
  - `int8-matmul`: dynamic int8 on MatMul only, convolutions stay fp32, reduced range.
  - `int8-weight`: `MatMulNBits` 8-bit weights, block 32, fp32 compute. It needs `onnx_ir`, which comes with onnxscript on Kaggle.

Part 2 (proposed now, measured on phones):
- p95 latency at batch 1 under 150 ms on a budget phone, under 50 ms on the test phone.
- Memory under 600 MB for the Maia worker (raised from 250 MB, Shrish approved Dec 17).
- Download under 45 MB for the shipped file (raised from 30 MB, Shrish approved Dec 17). Shrish approved fp16 (42.5 MB) as the shipped file on Dec 17.
- A fallback with Maia-2 off, and a kill switch flag.

## Kaggle job
- New job `maia` in `kaggle_run`: kernel `premove-maia-onnx`, the H4 dataset, maia2 with `--no-deps` as in H4, plus `onnxscript` for the dynamo fallback. No apt packages.
- `onnx`, `onnxruntime` and `onnxconverter-common` already come with the ml dependencies.

## Steps (tests first, synthetic arrays)
1. `ml/tests/test_maia_onnx.py`:
   - `elo_pairs` covers all 11 bins and repeats in a fixed order.
   - `masked_softmax` gives zero to illegal moves and sums to 1.
   - `compare` counts top-1 and top-3 agreement, total variation and the value gap. It is 1.0 on equal input and catches one flipped top move.
   - `latency_summary` gives p50 and p95 on known lists.
   - `gates` passes at 99%, fails at 98.9% and picks the smallest passing file.
   - `fixtures` keeps the on squares, the legal moves and the top move.
2. The module: the Kaggle run (`run`), the timing child (`time` subcommand), `log_manifest`.
3. `kaggle_run`: the `maia` job. Test in `test_kaggle_run.py`.
4. Kaggle `--limit 200`, then the full run. `fetch` to `ml/data/maia/`.
5. Laptop WASM run on the fixtures.
6. Card `ml/model-cards/maia-onnx.md`.

## Not in scope
- The browser encoder, the web worker, phone timing, WebGPU, the fallback and the kill switch (part 2).
- Shipping any ONNX file. No weights or ONNX files in git.

## Part 2 (later, needs phones)
1. A TypeScript encoder (board planes, move list, rating bins) tested against `fixtures.json`.
2. A Maia web worker with onnxruntime-web. WASM first, WebGPU where the device has it.
3. Phone runs on the test phone and two budget phones: load, p95, memory, WASM against WebGPU.
4. The fallback with Maia-2 off and a kill switch flag, both tested.
5. Hosting the chosen file on R2 with the MIT notice.

## Size
- About 300 lines of code plus tests.

## Dependencies
- maia2 0.11.0 (MIT): Kaggle only, as in H4. Not in `pyproject.toml`.
- onnxscript (MIT, Microsoft): Kaggle only, for the dynamo exporter fallback. Torch comes with the Kaggle image.
- onnxruntime-web 1.31.1 (MIT): laptop measurement only, in a scratch folder. Not in any `package.json`.
- None new in `pyproject.toml` or `package.json`.

## Docs
- `ml/model-cards/maia-onnx.md` (new), `plans/phase-g-h-rows.md` (H3 row only), `docs/product/design-notes.md` (one line), `docs/process/session-log.md` (one line). HANDOFF.md stays untouched.

## Self-review (docs/process/review-checklist.md)
1. Scope: H3 part 1 only. Phone and app work are part 2. Pass.
2. Fixed decisions: Maia-2 runs in the browser through ONNX Runtime Web. This PR prepares the file. Pass.
3. Dependencies: Kaggle-only and scratch-only tools, each with a reason and licence. Pass.
4. Licence: Maia-2 MIT, onnxruntime-web MIT. No GPL code. Pass.
5. Security: no secrets. The kaggle CLI reads its own token. Pass.
6. Tests first, named above. Pass.
7. Done means: the card with the four results and the gate calls. Pass.
8. Size: about 300 lines. Pass.
9. No speculative code: `fixtures.json` serves the WASM check now. Pass.
10. Plain language. Pass. 11. Docs step listed. Pass.

## Part 2: the encoder, the worker and the fallback (2026-12-17)
- Branch: `feat/maia-worker`. Phones are on hold, so this part builds only what the laptop can test.
- Done means: the TypeScript encoder matches the Python encoder on committed fixtures. A typed client gives move odds, or a clear "unavailable" result when Maia-2 is off, unset or broken.

### Fixtures (committed, small)
- Part 1 kept `fixtures.json` and `vocab.json` on Kaggle only. Part 2 takes them from the `premove-maia-onnx` kernel output.
- `web/lib/maia/fixtures.json`: 37 of the 200 rows, encoded by maia2's own `preprocessing`. 23 rows have black to move, 1 has an en passant square. Fields: `fen`, `elo_self`, `elo_oppo`, `on`, `legal`, `top`. About 40 KB.
- `vocab.json` is not committed. The encoder builds the 1,880 moves in code. A test checks the count and the SHA-256 of the joined list against the Kaggle file.
- Result: the encoder matched all 200 Kaggle rows (board planes and legal moves) in a one-off run. The committed test checks the 37.
- No fixture row has a promotion. A test builds one by hand and checks its four moves map into the promotion part of the list.

### Files
- `web/lib/maia/encode.ts`: the move list, rating bins, the mirror for black to move, the 18 board planes, the legal move indices (chess.js, already a dependency) and the masked softmax that turns logits into move odds in the real frame.
- `web/lib/maia/worker-core.ts`: the worker's message handler. It loads the model once and answers predict requests. It takes the session loader as an argument, so tests use a fake session.
- `web/lib/maia/maia.worker.ts`: the worker file. It imports `onnxruntime-web/wasm`, 1 thread, the WASM backend only. No other file imports onnxruntime-web.
- `web/lib/maia/client.ts`: `createMaia()` and `maiaConfig()`. `predict(fen, eloSelf, eloOppo)` returns `{ status: "ok", moves, ms }` or `{ status: "unavailable", reason }`. Reasons: `off`, `no-model`, `failed`.
- Tests: `encode.test.ts`, `worker-core.test.ts`, `client.test.ts`. Encoder tests come first.

### Flag and fallback
- `NEXT_PUBLIC_MAIA_ENABLED`: the kill switch. Only `true` turns Maia-2 on. Default off.
- `NEXT_PUBLIC_MAIA_MODEL_URL`: the model file. Empty means unavailable. Both go into `.env.example`.
- Off or no URL: no worker starts and nothing downloads.
- A load failure or a worker crash marks the client failed for the page's life. Later calls answer `failed` at once. A bad FEN fails only that call.
- No screen calls the client yet. G12 is the first caller.

### Dependency
- `onnxruntime-web` 1.31.1 (MIT, Microsoft). Reason: ONNX Runtime Web is the fixed choice for Maia-2 in the browser. No existing tool runs ONNX models.
- Size: the npm package unpacks to 151 MB, mostly builds we do not load. The `wasm` entry is 77 KB of JS (26 KB gzip) and one 14.8 MB WASM file (3.8 MB gzip). Only the worker imports it, so no page bundle grows.
- Dependencies it pulls: onnxruntime-common, protobufjs, long, flatbuffers, guid-typescript, platform. MIT, BSD-3-Clause, Apache-2.0 and ISC.

### Part 3 (phones, later)
1. Phone timing on the test phone and two budget phones: load, p95, memory.
2. WebGPU parity: fp16 compute on WebGPU against fp32, and WASM against WebGPU timing.
3. The fp16 download cast once to fp32 in the worker, to cut the 575 MB peak.
4. R2 hosting of the chosen file with the Maia-2 MIT notice and LICENSE text. Then set the model URL. The web image build (`web/Dockerfile`) must pass both settings as build arguments.
5. A first real bundle check: G12 brings the first import, so `next build` emits the worker then.

### Self-review (docs/process/review-checklist.md)
1. Scope: H3 part 2 laptop work only. Phone, WebGPU and R2 work is part 3. No screen. Pass.
2. Fixed decisions: Maia-2 runs in the browser through ONNX Runtime Web, in its own worker. Pass.
3. Dependencies: onnxruntime-web, with reason, licence and size above. Pass.
4. Licence: MIT. No GPL code. Stockfish untouched. Pass.
5. Security: no secrets. The two new variables are public build settings. Pass.
6. Tests: three test files named, encoder tests first. Pass.
7. Done means: web typecheck, lint, format:check and vitest on `lib/maia` pass. Pass.
8. Size: about 350 code lines and 280 test lines, plus 40 KB of fixture data. Pass.
9. No speculative code: no WebGPU path, no cast, no screen. Pass.
10. Plain language. Pass.
11. Docs: this plan, `plans/phase-g-h-rows.md` (H3 row), `docs/product/design-notes.md` and `docs/process/session-log.md`, one line each. Pass.
