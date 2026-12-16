import { describe, expect, it, vi } from "vitest";

import type { AttemptBody, CallOutcome } from "@/lib/session/api";
import { createSync, RETRY_DELAYS_MS, type SyncState } from "@/lib/session/sync";

const body = (n: number): AttemptBody => ({
  item_id: `item-${n}`,
  correct: true,
  hints_used: 0,
  skipped: false,
  time_ms: 1000,
  refutations: 0,
  punishments_found: 0,
});

// Fake calls that log each call and answer from a script. An empty script answers "ok".
function fakeCalls(script: Partial<Record<"start" | "attempt" | "complete", CallOutcome[]>> = {}) {
  const log: string[] = [];
  const next = (name: "start" | "attempt" | "complete") => script[name]?.shift() ?? "ok";
  const calls = {
    start: async () => {
      log.push("start");
      return next("start");
    },
    attempt: async (b: AttemptBody) => {
      log.push(`attempt ${b.item_id}`);
      return next("attempt");
    },
    complete: async () => {
      log.push("complete");
      return next("complete");
    },
  };
  return { calls, log };
}

// Builds a sync with an instant sleep that records its delays.
function setup(calls: ReturnType<typeof fakeCalls>["calls"]) {
  const states: SyncState[] = [];
  const delays: number[] = [];
  const sync = createSync(calls, {
    onChange: (state) => states.push(state),
    sleep: async (ms) => {
      delays.push(ms);
    },
  });
  return { sync, states, delays };
}

const last = (states: SyncState[]) => states[states.length - 1];

describe("createSync", () => {
  it("runs start, the attempts and complete in order", async () => {
    const { calls, log } = fakeCalls();
    const { sync, states } = setup(calls);

    sync.start();
    sync.attempt(body(1));
    sync.attempt(body(2));
    sync.attempt(body(3));
    sync.complete();

    await vi.waitFor(() => expect(last(states)).toBe("saved"));
    expect(log).toEqual([
      "start",
      "attempt item-1",
      "attempt item-2",
      "attempt item-3",
      "complete",
    ]);
    expect(states).toEqual(["saving", "saved"]);
  });

  it("runs a named idea after its attempt, and a refused one never stops the queue", async () => {
    const { calls, log } = fakeCalls();
    const name = vi.fn(async (): Promise<CallOutcome> => {
      log.push("name");
      return "refused";
    });
    const { sync, states } = setup({ ...calls, name } as typeof calls);

    sync.start();
    sync.attempt(body(1));
    sync.name({ item_id: "item-1", picked: "fork" });
    sync.attempt(body(2));
    sync.complete();

    await vi.waitFor(() => expect(last(states)).toBe("saved"));
    expect(name).toHaveBeenCalledOnce();
    expect(log).toEqual(["start", "attempt item-1", "name", "attempt item-2", "complete"]);
  });

  it("ignores a named idea without a name call", async () => {
    const { calls, log } = fakeCalls();
    const { sync, states } = setup(calls);

    sync.start();
    sync.name({ item_id: "item-1", picked: "fork" });

    await vi.waitFor(() => expect(last(states)).toBe("saved"));
    expect(log).toEqual(["start"]);
  });

  it("runs one task at a time and never waits on a save", async () => {
    let finishStart: (outcome: CallOutcome) => void = () => {};
    const { calls, log } = fakeCalls();
    const { sync, states } = setup({
      ...calls,
      start: () => {
        log.push("start");
        return new Promise<CallOutcome>((resolve) => (finishStart = resolve));
      },
    });

    sync.start();
    expect(sync.attempt(body(1))).toBeUndefined();
    await Promise.resolve();
    expect(log).toEqual(["start"]);
    expect(last(states)).toBe("saving");

    finishStart("ok");
    await vi.waitFor(() => expect(last(states)).toBe("saved"));
    expect(log).toEqual(["start", "attempt item-1"]);
  });

  it("retries an error with the set delays, and later tasks wait behind it", async () => {
    const { calls, log } = fakeCalls({ attempt: ["error", "error", "error", "ok"] });
    const { sync, states, delays } = setup(calls);

    sync.start();
    sync.attempt(body(1));
    sync.attempt(body(2));
    sync.complete();

    await vi.waitFor(() => expect(last(states)).toBe("saved"));
    expect(delays).toEqual([1000, 2000, 4000]);
    expect(delays).toEqual(RETRY_DELAYS_MS);
    expect(log).toEqual([
      "start",
      "attempt item-1",
      "attempt item-1",
      "attempt item-1",
      "attempt item-1",
      "attempt item-2",
      "complete",
    ]);
  });

  it("pauses as failed after four errors, and retry resumes", async () => {
    const { calls, log } = fakeCalls({ attempt: ["error", "error", "error", "error"] });
    const { sync, states } = setup(calls);

    sync.start();
    sync.attempt(body(1));
    sync.complete();

    await vi.waitFor(() => expect(last(states)).toBe("failed"));
    expect(log.filter((line) => line === "attempt item-1")).toHaveLength(4);
    expect(log).not.toContain("complete");

    sync.retry();
    await vi.waitFor(() => expect(last(states)).toBe("saved"));
    expect(log.slice(-2)).toEqual(["attempt item-1", "complete"]);
    expect(states).toEqual(["saving", "failed", "saving", "saved"]);
  });

  it("holds new tasks while failed until retry", async () => {
    const { calls, log } = fakeCalls({ start: ["error", "error", "error", "error"] });
    const { sync, states } = setup(calls);

    sync.start();
    await vi.waitFor(() => expect(last(states)).toBe("failed"));
    sync.attempt(body(1));
    await Promise.resolve();
    expect(log).not.toContain("attempt item-1");

    sync.retry();
    await vi.waitFor(() => expect(last(states)).toBe("saved"));
    expect(log.slice(-2)).toEqual(["start", "attempt item-1"]);
  });

  it.each(["refused", "signed-out"] as const)("stops the queue on %s", async (outcome) => {
    const { calls, log } = fakeCalls({ attempt: ["ok", outcome] });
    const { sync, states } = setup(calls);

    sync.start();
    sync.attempt(body(1));
    sync.attempt(body(2));
    sync.attempt(body(3));
    sync.complete();

    await vi.waitFor(() => expect(last(states)).toBe(outcome));
    sync.attempt(body(4));
    sync.retry();
    await Promise.resolve();
    expect(log).toEqual(["start", "attempt item-1", "attempt item-2"]);
    expect(states).toEqual(["saving", outcome]);
  });
});
