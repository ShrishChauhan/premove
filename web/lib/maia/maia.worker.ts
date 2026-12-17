// The Maia-2 web worker. Only this file imports onnxruntime-web (MIT), so no page bundle
// carries it. WASM backend, 1 thread. WebGPU is part 3 of H3 (plans/h3-maia-browser.md).
import * as ort from "onnxruntime-web/wasm";

import { createHandler, type MaiaRequest } from "@/lib/maia/worker-core";

ort.env.wasm.numThreads = 1;

const long = (value: number) => new ort.Tensor("int64", BigInt64Array.from([BigInt(value)]), [1]);

const handle = createHandler(async (url) => {
  const session = await ort.InferenceSession.create(url, { executionProviders: ["wasm"] });
  return async (boards, eloSelf, eloOppo) => {
    const out = await session.run({
      boards: new ort.Tensor("float32", boards, [1, 18, 8, 8]),
      elo_self: long(eloSelf),
      elo_oppo: long(eloOppo),
    });
    const logits = out.logits?.data;
    if (!(logits instanceof Float32Array)) throw new Error("model gave no logits");
    return logits;
  };
});

self.onmessage = async (event: MessageEvent<MaiaRequest>) => {
  self.postMessage(await handle(event.data));
};
