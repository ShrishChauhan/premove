import { describe, expect, it, vi } from "vitest";

import type { LinesResult } from "@/lib/lichess/games";
import type { PlanResult, UploadResult } from "@/lib/import/api";
import { type ImportDeps, runImport } from "@/lib/import/run-import";

const PLAN = { username: "alice", since_ms: 1764547200000, max: 200 };

function deps(fields: {
  plan?: PlanResult;
  lines?: LinesResult;
  upload?: UploadResult;
  signal?: AbortSignal;
}) {
  return {
    fetchPlan: vi.fn(async () => fields.plan ?? { ok: true as const, plan: PLAN }),
    fetchLines: vi.fn(async () => fields.lines ?? { ok: true as const, lines: ["l1", "l2"] }),
    upload: vi.fn(async () => fields.upload ?? { ok: true as const, newGames: 2 }),
    signal: fields.signal,
  } satisfies ImportDeps;
}

describe("runImport", () => {
  it("fetches with the plan's window and uploads the lines once", async () => {
    const d = deps({});

    expect(await runImport(d)).toEqual({ kind: "done", newGames: 2 });
    expect(d.fetchLines).toHaveBeenCalledWith("alice", {
      max: 200,
      since: 1764547200000,
      signal: undefined,
    });
    expect(d.upload).toHaveBeenCalledTimes(1);
    expect(d.upload).toHaveBeenCalledWith(["l1", "l2"], { signal: undefined });
  });

  it("leaves since out on the first import", async () => {
    const d = deps({ plan: { ok: true, plan: { ...PLAN, since_ms: null, max: 100 } } });

    await runImport(d);
    expect(d.fetchLines).toHaveBeenCalledWith("alice", {
      max: 100,
      since: undefined,
      signal: undefined,
    });
  });

  it("uploads zero lines, so the last import time moves", async () => {
    const d = deps({ lines: { ok: true, lines: [] }, upload: { ok: true, newGames: 0 } });

    expect(await runImport(d)).toEqual({ kind: "done", newGames: 0 });
    expect(d.upload).toHaveBeenCalledWith([], { signal: undefined });
  });

  it("skips the upload after a Lichess failure", async () => {
    const d = deps({ lines: { ok: false, status: 429, error: "rate-limited" } });

    expect(await runImport(d)).toEqual({ kind: "skipped" });
    expect(d.upload).not.toHaveBeenCalled();
  });

  it("skips quietly when the server refuses the plan with 429 or 404", async () => {
    const d = deps({ plan: "skip" });

    expect(await runImport(d)).toEqual({ kind: "skipped" });
    expect(d.fetchLines).not.toHaveBeenCalled();
  });

  it("skips quietly when the upload gets a 429", async () => {
    expect(await runImport(deps({ upload: "skip" }))).toEqual({ kind: "skipped" });
  });

  it.each(["signed-out", "error"] as const)("ends %s when the plan call says so", async (kind) => {
    const d = deps({ plan: kind });

    expect(await runImport(d)).toEqual({ kind });
    expect(d.fetchLines).not.toHaveBeenCalled();
  });

  it("ends signed-out when the upload gets a 401", async () => {
    expect(await runImport(deps({ upload: "signed-out" }))).toEqual({ kind: "signed-out" });
  });

  it("stops on abort and uploads nothing", async () => {
    const controller = new AbortController();
    const d = deps({ signal: controller.signal });
    d.fetchLines.mockImplementation(async () => {
      controller.abort();
      throw new DOMException("aborted", "AbortError");
    });

    expect(await runImport(d)).toEqual({ kind: "cancelled" });
    expect(d.upload).not.toHaveBeenCalled();
  });

  it("ends error when a call throws without an abort", async () => {
    const d = deps({});
    d.fetchPlan.mockRejectedValue(new Error("boom"));

    expect(await runImport(d)).toEqual({ kind: "error" });
  });
});
