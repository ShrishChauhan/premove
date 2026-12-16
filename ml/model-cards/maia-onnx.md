# Model card: Maia-2 rapid in ONNX (H3 part 1)

- Session: H3
- Date: 2026-12-17
- Status: part 1 final. Phone results come in part 2.

## Task
Maia-2 gives the odds that a player of a rating plays each move. G8 and G12 need those odds on the device. This card checks that smaller ONNX files keep Maia-2's choices, and records sizes and timings.

## Licences
- Maia-2 code: MIT (CSSLab, https://github.com/CSSLab/maia2, v0.11.0).
- Maia-2 rapid weights: MIT, confirmed by the author on Dec 1. Ship the copyright notice and LICENSE text beside the file.
- onnxruntime-web 1.31.1 and onnxruntime: MIT.

## Data
- 10,000 positions from the H4 Kaggle dataset `premove-human-optimal-v1`.
- 4,000 real rapid mistakes with the players' own ratings (1200 and 1600 bands).
- 6,000 validation-split puzzle positions. Their ratings cycle over all 11 Maia-2 bins for both sides.
- Encoding: maia2's own `preprocessing`. The browser encoder comes in part 2.

## Method
- Export: maia2 rapid in torch 2.11, TorchScript exporter, opset 17, dynamic batch. Outputs: move logits (1,880 moves) and the value logit.
- fp16: `onnxruntime.transformers.float16`, float32 inputs and outputs.
- int8: dynamic quantization of all weights and activations, per channel.
- int8-matmul and int8-weight were added after int8 failed on the 200-position sample (81.5%). int8-matmul quantizes MatMul only and keeps the convolutions in fp32. int8-weight stores MatMul weights in 8 bits (`MatMulNBits`, block 32) and computes in fp32.
- Parity: top-1 legal move against ONNX fp32, with a 95% Wilson interval. Also top-3 set agreement and the mean total variation of the move odds.
- Kaggle CPU timing: onnxruntime 1.32, 1 thread, batch 1, 1,000 positions, each file in its own process.
- Laptop WASM timing: onnxruntime-web 1.31.1 in Node 24, 1 thread, 200 positions from `fixtures.json`. Node runs the same WASM build as the browser.

## Gates (set before the run)
- Export check: ONNX fp32 matches torch on 99.9% or more of top-1 moves.
- Parity: 99% or more top-1 agreement with fp32.

## Results
Kaggle kernel `premove-maia-onnx` version 3, code commit 1e53e6f, 905 s. Report: `ml/data/maia/maia-onnx-v1/report.json`.

| File | Size | Top-1 vs fp32 | 95% interval | Top-3 set | Mean TV | Gate |
|---|---|---|---|---|---|---|
| fp32 vs torch | 85.0 MB | 100% | 99.96 to 100 | 100% | 0.000001 | pass |
| fp16 | 42.5 MB | 99.95% | 99.88 to 99.98 | 99.8% | 0.0004 | pass |
| int8 | 21.5 MB | 86.6% | 86.0 to 87.3 | 69.5% | 0.104 | fail |
| int8-matmul | 39.4 MB | 98.2% | 97.9 to 98.5 | 95.2% | 0.014 | fail |
| int8-weight | 47.1 MB | 99.78% | 99.67 to 99.85 | 99.2% | 0.002 | pass |

Kaggle CPU (native onnxruntime, 1 thread, batch 1):

| File | Load | p50 | p95 | Peak memory |
|---|---|---|---|---|
| fp32 | 0.33 s | 19.6 ms | 20.4 ms | 268 MB |
| fp16 | 0.32 s | 19.7 ms | 20.5 ms | 300 MB |
| int8 | 0.15 s | 57.8 ms | 59.6 ms | 180 MB |
| int8-matmul | 0.21 s | 15.4 ms | 16.3 ms | 217 MB |
| int8-weight | 0.20 s | 65.3 ms | 67.2 ms | 223 MB |

Laptop WASM (onnxruntime-web in Node, 1 thread, batch 1, 200 positions). Peak memory is the Node process, about 43 MB before loading:

| File | Load | First call | p50 | p95 | Peak memory | Top-1 vs fp32 |
|---|---|---|---|---|---|---|
| fp32 | 2.49 s | 133 ms | 56 ms | 77 ms | 414 MB | 100% |
| fp16 | 1.89 s | 163 ms | 54 ms | 76 ms | 575 MB | 100% |
| int8 | 0.69 s | 330 ms | 235 ms | 279 ms | 258 MB | 81.5% |
| int8-matmul | 0.79 s | 150 ms | 56 ms | 70 ms | 274 MB | 97% |
| int8-weight | 0.77 s | 243 ms | 166 ms | 202 ms | 296 MB | 99.5% |

## Decision
- fp16 is the part 2 candidate: half the download, 99.95% top-1, and the same WASM speed as fp32.
- On the CPU and in WASM, fp16 computes in fp32. onnxruntime inserts casts, so the weights expand at load. Its WASM peak memory (575 MB) is above fp32's (414 MB). Part 2 should test an fp16 download that is cast to fp32 once, and fp16 compute on WebGPU.
- int8 fails parity and runs slower in WASM. int8-matmul also fails. int8-weight passes but is larger than fp16 and 3 times slower in WASM.
- Phone budgets (proposed in the plan): p95 under 150 ms on a budget phone, memory under 250 MB, download under 30 MB. On the laptop, fp32 and fp16 already pass the latency budget and miss the memory and download budgets. Part 2 decides with phone numbers.

## Limits
- fp16 parity on the CPU measures fp16 weights only. WebGPU computes in fp16, so part 2 must recheck parity there.
- The laptop WASM run uses 200 positions and Node, not a browser tab.
- Kaggle CPU timings use native code with AVX. Phones run WASM or WebGPU.

## Reproduce

```
uv run --package premove-ml python -m premove_ml.kaggle_run push --job maia --user <name>
uv run --package premove-ml python -m premove_ml.kaggle_run fetch --job maia --user <name>
npm install --prefix <scratch> onnxruntime-web@1.31.1
node ml/experiments/maia-wasm/time.mjs <scratch> ml/data/maia/maia-onnx-v1/fixtures.json ml/data/maia/maia-onnx-v1/maia2-rapid-fp16.onnx
```

- Git commit: 1e53e6f
- MLflow: experiment `maia-onnx`, run from `kaggle_run fetch`.
