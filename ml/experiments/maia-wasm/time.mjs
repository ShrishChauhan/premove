// Time one Maia-2 ONNX file with onnxruntime-web (WASM, 1 thread) in Node, on the H3 fixtures.
// Node runs the same WASM build as the browser. onnxruntime-web is not a repo dependency:
// install it in a scratch folder and pass that folder.
//
//   node ml/experiments/maia-wasm/time.mjs <ort-dir> <fixtures.json> <model.onnx>

import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import os from "node:os";
import path from "node:path";

const [ortDir, fixturesPath, model] = process.argv.slice(2);
const MIN_FREE_MB = 600;
const mb = (bytes) => Math.round(bytes / 2 ** 20);
const freeMb = mb(os.freemem());
if (freeMb < MIN_FREE_MB) {
  console.log(JSON.stringify({ model: path.basename(model), skipped: `free RAM ${freeMb} MB` }));
  process.exit(0);
}
const ort = createRequire(path.join(path.resolve(ortDir), "index.js"))("onnxruntime-web");
ort.env.wasm.numThreads = 1;

// Maia-2 rating bins: 0 under 1100, 1 to 9 per 100 points, 10 from 2000.
const bin = (elo) => (elo < 1100 ? 0 : elo >= 2000 ? 10 : Math.floor((elo - 1100) / 100) + 1);
const long = (value) => new ort.Tensor("int64", BigInt64Array.from([BigInt(value)]), [1]);
const percentile = (values, q) => {
  const s = [...values].sort((a, b) => a - b);
  const i = (s.length - 1) * q;
  const lo = Math.floor(i);
  return s[lo] + (s[Math.min(lo + 1, s.length - 1)] - s[lo]) * (i - lo);
};
const round = (x) => Math.round(x * 100) / 100;

const rows = JSON.parse(readFileSync(fixturesPath, "utf8"));
const before = process.memoryUsage().rss;
let started = performance.now();
const session = await ort.InferenceSession.create(readFileSync(model), {
  executionProviders: ["wasm"],
});
const loadMs = performance.now() - started;
const ms = [];
let agree = 0;
let peak = process.memoryUsage().rss;
for (const row of rows) {
  const boards = new Float32Array(18 * 64);
  for (const i of row.on) boards[i] = 1;
  const feeds = {
    boards: new ort.Tensor("float32", boards, [1, 18, 8, 8]),
    elo_self: long(bin(row.elo_self)),
    elo_oppo: long(bin(row.elo_oppo)),
  };
  started = performance.now();
  const out = await session.run(feeds);
  ms.push(performance.now() - started);
  const logits = out.logits.data;
  let best = -1;
  for (const i of row.legal) if (best < 0 || logits[i] > logits[best]) best = i;
  agree += best === row.top ? 1 : 0;
  peak = Math.max(peak, process.memoryUsage().rss);
}
await session.release();
const rest = ms.slice(1);
console.log(
  JSON.stringify({
    model: path.basename(model),
    ort: ort.env.versions.web,
    n: rows.length,
    load_ms: round(loadMs),
    first_ms: round(ms[0]),
    p50: round(percentile(rest, 0.5)),
    p95: round(percentile(rest, 0.95)),
    top1_vs_fp32: agree / rows.length,
    rss_before_mb: mb(before),
    peak_rss_mb: mb(peak),
  }),
);
