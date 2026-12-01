import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { AnalyzeOnOpen } from "@/app/analyze-on-open";
import { runPending } from "@/lib/analysis/run-pending";
import { browserImport, type ImportState } from "@/lib/import/run-import";

vi.mock("@/lib/import/run-import", () => ({ browserImport: vi.fn() }));
vi.mock("@/lib/analysis/run-pending", () => ({ runPending: vi.fn() }));
vi.mock("@/lib/engine/worker-engine", () => ({
  ENGINE_URL: "/engine/test.js",
  startEngine: vi.fn(),
}));

afterEach(cleanup);

beforeEach(() => {
  vi.resetAllMocks();
  vi.mocked(browserImport).mockResolvedValue({ kind: "done", newGames: 0 });
  vi.mocked(runPending).mockResolvedValue({ kind: "done", done: 0, skipped: 0 });
});

test("imports first, then analyzes", async () => {
  const order: string[] = [];
  vi.mocked(browserImport).mockImplementation(async () => {
    order.push("import");
    return { kind: "done", newGames: 3 };
  });
  vi.mocked(runPending).mockImplementation(async () => {
    order.push("analyze");
    return { kind: "done", done: 0, skipped: 0 };
  });
  render(<AnalyzeOnOpen />);

  await waitFor(() => expect(order).toEqual(["import", "analyze"]));
  expect(browserImport).toHaveBeenCalledTimes(1);
  expect(runPending).toHaveBeenCalledTimes(1);
});

test("shows a status while the import runs", async () => {
  vi.mocked(browserImport).mockReturnValue(new Promise(() => {}));
  render(<AnalyzeOnOpen />);

  expect((await screen.findByTestId("analysis-status")).textContent).toBe("Importing new games");
  expect(runPending).not.toHaveBeenCalled();
});

test.each<[string, () => Promise<ImportState>]>([
  ["ends in error", async () => ({ kind: "error" })],
  ["is skipped", async () => ({ kind: "skipped" })],
  ["throws", async () => Promise.reject(new Error("boom"))],
])("analysis still runs when the import %s", async (_, outcome) => {
  vi.mocked(browserImport).mockImplementation(outcome);
  render(<AnalyzeOnOpen />);

  await waitFor(() => expect(runPending).toHaveBeenCalledTimes(1));
});

test("without importFirst it only analyzes", async () => {
  render(<AnalyzeOnOpen importFirst={false} />);

  await waitFor(() => expect(runPending).toHaveBeenCalledTimes(1));
  expect(browserImport).not.toHaveBeenCalled();
});

test("an analysis that throws shows the error text", async () => {
  vi.mocked(runPending).mockRejectedValue(new Error("boom"));
  render(<AnalyzeOnOpen />);

  expect((await screen.findByTestId("analysis-status")).textContent).toBe(
    "New games could not be analyzed. They will be tried on your next visit.",
  );
});

test("unmount aborts the import", async () => {
  let signal: AbortSignal | undefined;
  vi.mocked(browserImport).mockImplementation((s) => {
    signal = s;
    return new Promise(() => {});
  });
  const { unmount } = render(<AnalyzeOnOpen />);
  await waitFor(() => expect(signal).toBeDefined());

  unmount();
  expect(signal!.aborted).toBe(true);
  expect(runPending).not.toHaveBeenCalled();
});
