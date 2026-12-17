import { afterEach, describe, expect, it, vi } from "vitest";

import {
  deleteDeviceData,
  isCurrent,
  providerOf,
  reportKey,
  STORE_VERSION,
} from "@/lib/report/store";

// jsdom has no IndexedDB. The Playwright report-flow spec covers saving and loading.
describe("reportKey", () => {
  it("ignores case and spaces around the username", () => {
    expect(reportKey("  Thibault ")).toBe("thibault");
  });

  it("keeps the bare name for Lichess, so reports saved before Chess.com still load", () => {
    expect(reportKey("Thibault", "lichess")).toBe("thibault");
  });

  it("prefixes a Chess.com name, so the same name on two sites keeps two reports", () => {
    expect(reportKey(" Hikaru ", "chesscom")).toBe("chesscom:hikaru");
    expect(reportKey("Hikaru", "chesscom")).not.toBe(reportKey("Hikaru", "lichess"));
  });
});

describe("providerOf", () => {
  it("reads a record without a provider as Lichess", () => {
    expect(providerOf({})).toBe("lichess");
    expect(providerOf({ provider: "chesscom" })).toBe("chesscom");
  });
});

describe("isCurrent", () => {
  const record = {
    version: STORE_VERSION,
    username: "thibault",
    kind: "full",
    savedAt: "2026-10-22T12:00:00.000Z",
    report: {},
  };

  it("accepts a record with the current version", () => {
    expect(isCurrent(record)).toBe(true);
  });

  it("rejects another version, a missing report and non-objects", () => {
    expect(isCurrent({ ...record, version: STORE_VERSION + 1 })).toBe(false);
    expect(isCurrent({ ...record, report: undefined })).toBe(false);
    expect(isCurrent(undefined)).toBe(false);
    expect(isCurrent("report")).toBe(false);
  });
});

describe("deleteDeviceData", () => {
  afterEach(() => vi.unstubAllGlobals());

  function stubDelete() {
    const req: Partial<IDBOpenDBRequest> = {};
    const deleteDatabase = vi.fn(() => req);
    vi.stubGlobal("indexedDB", { deleteDatabase });
    return { req, deleteDatabase };
  }

  it("deletes the premove database and the engine cache", () => {
    const { deleteDatabase } = stubDelete();
    void deleteDeviceData();
    expect(deleteDatabase).toHaveBeenCalledWith("premove");
    expect(deleteDatabase).toHaveBeenCalledWith("premove-engine");
  });

  it.each(["onsuccess", "onblocked", "onerror"] as const)("resolves on %s", async (event) => {
    const { req } = stubDelete();
    const done = deleteDeviceData();
    const handler = req[event] as (() => void) | null | undefined;
    if (!handler) throw new Error(`no ${event} handler`);
    handler();
    await expect(done).resolves.toBeUndefined();
  });
});
