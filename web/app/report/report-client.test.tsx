import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import type { Report } from "@premove/chess-core";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { renderToString } from "react-dom/server";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { ReportClient } from "@/app/report/report-client";
import { NOT_AFFILIATED } from "@/lib/chesscom/copy";
import * as run from "@/lib/report/run-report";
import * as reports from "@/lib/report/store";

const GOLDEN: Report = JSON.parse(
  readFileSync(
    resolve(process.cwd(), "../packages/chess-core/fixtures/golden-report.json"),
    "utf8",
  ),
);

const SAVED: reports.SavedReport = {
  version: reports.STORE_VERSION,
  provider: "chesscom",
  username: "CCGuest",
  kind: "full",
  savedAt: "2026-12-05T10:00:00.000Z",
  report: { ...GOLDEN, username: "CCGuest" },
};

let fetchSpy: ReturnType<typeof vi.fn>;
let runReport: ReturnType<typeof vi.spyOn>;

beforeEach(() => {
  fetchSpy = vi.fn(async () => new Response("{}", { status: 500 }));
  vi.stubGlobal("fetch", fetchSpy);
  vi.spyOn(reports, "loadReport").mockResolvedValue(undefined);
  runReport = vi.spyOn(run, "runReport").mockResolvedValue({ kind: "cancelled" });
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

test("the site choice changes the label and shows the Chess.com line only for Chess.com", () => {
  render(<ReportClient initialSite="lichess" initialUser="" />);
  expect(screen.getByLabelText("Lichess username")).toBeTruthy();
  expect(screen.queryByText(NOT_AFFILIATED)).toBeNull();

  fireEvent.click(screen.getByLabelText("Chess.com"));

  expect(screen.getByLabelText("Chess.com username")).toBeTruthy();
  expect(screen.getByText(NOT_AFFILIATED)).toBeTruthy();
});

test("reopening a saved Chess.com report shows it and makes no Chess.com request", async () => {
  vi.mocked(reports.loadReport).mockResolvedValue(SAVED);

  render(<ReportClient initialSite="chesscom" initialUser="CCGuest" />);

  expect(await screen.findByText("Saved on this device")).toBeTruthy();
  expect(reports.loadReport).toHaveBeenCalledWith("CCGuest", "chesscom");
  expect(runReport).not.toHaveBeenCalled();
  expect(fetchSpy).not.toHaveBeenCalled();
});

test("Analyze on a saved full Chess.com report shows it again without a request", async () => {
  vi.mocked(reports.loadReport).mockResolvedValue(SAVED);
  render(<ReportClient initialSite="chesscom" initialUser="CCGuest" />);
  await screen.findByText("Saved on this device");

  fireEvent.click(screen.getByRole("button", { name: "Analyze" }));

  await waitFor(() => expect(reports.loadReport).toHaveBeenCalledTimes(2));
  expect(await screen.findByText("Saved on this device")).toBeTruthy();
  expect(runReport).not.toHaveBeenCalled();
  expect(fetchSpy).not.toHaveBeenCalled();
});

test("Analyze on a new Chess.com name runs the report and keeps the site in the URL", async () => {
  render(<ReportClient initialSite="chesscom" initialUser="" />);

  fireEvent.change(screen.getByLabelText("Chess.com username"), { target: { value: "CCGuest" } });
  fireEvent.click(screen.getByRole("button", { name: "Analyze" }));

  await waitFor(() => expect(runReport).toHaveBeenCalledTimes(1));
  expect(runReport.mock.calls[0]![0]).toBe("CCGuest");
  expect(window.location.search).toBe("?site=chesscom&user=CCGuest");
});

test("a saved full report shows the summary cards", async () => {
  vi.mocked(reports.loadReport).mockResolvedValue(SAVED);

  render(<ReportClient initialSite="chesscom" initialUser="CCGuest" />);

  const summary = await screen.findByTestId("report-summary");
  expect(summary.textContent).toContain("1,402");
  const kind = screen.getByTestId("report-kind");
  expect(kind.textContent).toBe("Full report");
  expect(kind.dataset.kind).toBe("full");
  expect(screen.getByRole("button", { name: "Analyze" }).className).toContain("btn-primary");
});

/** A run that fetches until its signal aborts, then ends cancelled. */
function runUntilCancel() {
  runReport.mockImplementation(async (_name: string, deps: run.ReportDeps) => {
    deps.onUpdate?.({ kind: "fetching" });
    await new Promise((resolve) => deps.signal?.addEventListener("abort", resolve));
    deps.onUpdate?.({ kind: "cancelled" });
    return { kind: "cancelled" };
  });
}

function analyze(name: string) {
  fireEvent.change(screen.getByLabelText("Lichess username"), { target: { value: name } });
  fireEvent.click(screen.getByRole("button", { name: "Analyze" }));
}

test("Cancel shows only while a report runs, and focus moves to Analyze after it", async () => {
  runUntilCancel();
  render(<ReportClient initialSite="lichess" initialUser="" />);
  expect(screen.queryByRole("button", { name: "Cancel" })).toBeNull();

  analyze("guest");
  const cancel = await screen.findByRole("button", { name: "Cancel" });
  cancel.focus();
  fireEvent.click(cancel);

  await waitFor(() => {
    expect(screen.queryByRole("button", { name: "Cancel" })).toBeNull();
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "Analyze" }));
  });
});

test("the status region holds phase words only, never move counts", async () => {
  let deps: run.ReportDeps | undefined;
  let finish: (state: run.ReportState) => void = () => {};
  runReport.mockImplementation(async (_name: string, given: run.ReportDeps) => {
    deps = given;
    given.onUpdate?.({ kind: "fetching" });
    return new Promise<run.ReportState>((resolve) => (finish = resolve));
  });
  render(<ReportClient initialSite="lichess" initialUser="" />);
  const status = screen.getByRole("status");
  expect(status.className).toContain("sr-only");
  expect(status.textContent).toBe("");

  analyze("guest");
  await waitFor(() => expect(status.textContent).toBe("Fetching games from Lichess"));

  const progress = { movesDone: 3, movesTotal: 40, gamesDone: 1, gamesTotal: 5 };
  act(() => deps?.onUpdate?.({ kind: "analyzing", progress } as run.ReportState));
  expect(status.textContent).toBe("Analyzing your games");
  expect(screen.getByTestId("report-status").textContent).toContain("3 of 40 moves");

  const done = { kind: "cancelled" } as const;
  await act(async () => {
    deps?.onUpdate?.(done);
    finish(done);
  });
  expect(status.textContent).toBe("Cancelled");
});

test("the site radios are clear overlays, not visually hidden", () => {
  render(<ReportClient initialSite="lichess" initialUser="" />);
  for (const name of ["Lichess", "Chess.com"]) {
    const radio = screen.getByRole("radio", { name });
    expect(radio.className).toContain("opacity-0");
    expect(radio.className).not.toContain("sr-only");
  }
});

test("Analyze is disabled in the server HTML and enabled once hydrated", () => {
  const html = renderToString(<ReportClient initialSite="lichess" initialUser="" />);
  const page = new DOMParser().parseFromString(html, "text/html");
  const serverButton = [...page.querySelectorAll("button")].find(
    (button) => button.textContent === "Analyze",
  );
  expect(serverButton?.disabled).toBe(true);

  render(<ReportClient initialSite="lichess" initialUser="" />);

  expect(screen.getByRole("button", { name: "Analyze" }).hasAttribute("disabled")).toBe(false);
});
