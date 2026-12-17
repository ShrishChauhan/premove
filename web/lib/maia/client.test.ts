import { describe, expect, it, vi } from "vitest";

import { createMaia, maiaConfig, type MaiaPort } from "@/lib/maia/client";
import type { MaiaReply, MaiaRequest } from "@/lib/maia/worker-core";

const FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
const ON = { enabled: true, modelUrl: "/maia.onnx" };

// A fake worker. `answer` builds the reply to each request, or null for no reply.
function fakePort(answer: (request: MaiaRequest) => Omit<MaiaReply, "id"> | null) {
  const port: MaiaPort & { sent: MaiaRequest[]; terminated: boolean } = {
    sent: [],
    terminated: false,
    onmessage: null,
    onerror: null,
    postMessage(request) {
      port.sent.push(request);
      const reply = answer(request);
      if (!reply) return;
      const data = { ...reply, id: request.id } as MaiaReply;
      queueMicrotask(() => port.onmessage?.(new MessageEvent("message", { data })));
    },
    terminate() {
      port.terminated = true;
    },
  };
  return port;
}

const okReply = { ok: true, moves: [{ uci: "e2e4", p: 1 }], ms: 3 } as const;

describe("maiaConfig", () => {
  it("is off unless the flag is exactly true", () => {
    vi.stubEnv("NEXT_PUBLIC_MAIA_ENABLED", "1");
    vi.stubEnv("NEXT_PUBLIC_MAIA_MODEL_URL", "/m.onnx");
    expect(maiaConfig()).toEqual({ enabled: false, modelUrl: "/m.onnx" });
    vi.stubEnv("NEXT_PUBLIC_MAIA_ENABLED", "true");
    expect(maiaConfig().enabled).toBe(true);
    vi.unstubAllEnvs();
  });
});

describe("createMaia", () => {
  it("answers unavailable and starts no worker when the kill switch is off", async () => {
    const spawn = vi.fn(() => fakePort(() => okReply));
    const maia = createMaia({ enabled: false, modelUrl: "/maia.onnx" }, spawn);
    expect(await maia.predict(FEN, 1500, 1500)).toEqual({ status: "unavailable", reason: "off" });
    expect(spawn).not.toHaveBeenCalled();
  });

  it("answers unavailable when no model URL is set", async () => {
    const spawn = vi.fn(() => fakePort(() => okReply));
    const maia = createMaia({ enabled: true, modelUrl: "" }, spawn);
    expect(await maia.predict(FEN, 1500, 1500)).toEqual({
      status: "unavailable",
      reason: "no-model",
    });
    expect(spawn).not.toHaveBeenCalled();
  });

  it("returns the worker's move odds and reuses one worker", async () => {
    const port = fakePort(() => okReply);
    const spawn = vi.fn(() => port);
    const maia = createMaia(ON, spawn);
    expect(await maia.predict(FEN, 1500, 1600)).toEqual({
      status: "ok",
      moves: okReply.moves,
      ms: 3,
    });
    await maia.predict(FEN, 1500, 1600);
    expect(spawn).toHaveBeenCalledTimes(1);
    expect(port.sent[0]).toMatchObject({
      url: "/maia.onnx",
      fen: FEN,
      eloSelf: 1500,
      eloOppo: 1600,
    });
  });

  it("stops after a fatal error", async () => {
    const port = fakePort(() => ({ ok: false, error: "404", fatal: true }));
    const maia = createMaia(ON, () => port);
    const failed = { status: "unavailable", reason: "failed" };
    expect(await maia.predict(FEN, 1500, 1500)).toEqual(failed);
    expect(port.terminated).toBe(true);
    expect(await maia.predict(FEN, 1500, 1500)).toEqual(failed);
    expect(port.sent).toHaveLength(1);
  });

  it("keeps going after a bad position", async () => {
    let bad = true;
    const port = fakePort(() => (bad ? { ok: false, error: "fen", fatal: false } : okReply));
    const maia = createMaia(ON, () => port);
    expect((await maia.predict("bad", 1500, 1500)).status).toBe("unavailable");
    bad = false;
    expect((await maia.predict(FEN, 1500, 1500)).status).toBe("ok");
  });

  it("stops when the worker crashes", async () => {
    const port = fakePort(() => null);
    const maia = createMaia(ON, () => port);
    const pending = maia.predict(FEN, 1500, 1500);
    port.onerror?.(new ErrorEvent("error"));
    expect(await pending).toEqual({ status: "unavailable", reason: "failed" });
    expect(port.terminated).toBe(true);
  });

  it("stops when the worker never answers", async () => {
    vi.useFakeTimers();
    const port = fakePort(() => null);
    const maia = createMaia(ON, () => port);
    const pending = maia.predict(FEN, 1500, 1500);
    await vi.runAllTimersAsync();
    expect(await pending).toEqual({ status: "unavailable", reason: "failed" });
    vi.useRealTimers();
  });
});
