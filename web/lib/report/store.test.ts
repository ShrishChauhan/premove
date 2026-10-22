import { describe, expect, it } from "vitest";

import { isCurrent, reportKey, STORE_VERSION } from "@/lib/report/store";

// jsdom has no IndexedDB. The Playwright report-flow spec covers saving and loading.
describe("reportKey", () => {
  it("ignores case and spaces around the username", () => {
    expect(reportKey("  Thibault ")).toBe("thibault");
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
