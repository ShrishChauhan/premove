import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import type { Report } from "@premove/chess-core";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { renderToString } from "react-dom/server";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { ReportClient } from "@/app/report/report-client";
import { NOT_AFFILIATED } from "@/lib/chesscom/copy";
import * as cache from "@/lib/engine/cache-store";
import * as run from "@/lib/report/run-report";
import * as reports from "@/lib/report/store";
import * as guests from "@/lib/session/guest-store";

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

// One planned item. The report only reads the count, so its fields are left out.
const GUEST: guests.GuestRecord = {
  version: guests.GUEST_VERSION,
  clientId: "00000000-0000-4000-8000-000000000001",
  provider: "chesscom",
  username: "CCGuest",
  createdAt: "2026-12-05T10:00:00.000Z",
  status: "scheduled",
  upload: "pending",
  items: [{} as guests.GuestItem],
  attempts: [],
};

const sessionLink = () => screen.queryByRole("link", { name: "Play your first session" });

let fetchSpy: ReturnType<typeof vi.fn>;
let runReport: ReturnType<typeof vi.spyOn>;

beforeEach(() => {
  fetchSpy = vi.fn(async () => new Response("{}", { status: 500 }));
  vi.stubGlobal("fetch", fetchSpy);
  vi.spyOn(reports, "loadReport").mockResolvedValue(undefined);
  vi.spyOn(guests, "loadGuest").mockResolvedValue(undefined);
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

test("a reopened report links to the planned first session", async () => {
  vi.mocked(reports.loadReport).mockResolvedValue(SAVED);
  vi.mocked(guests.loadGuest).mockResolvedValue(GUEST);
  render(<ReportClient initialSite="chesscom" initialUser="CCGuest" />);
  await screen.findByTestId("report-summary");
  expect(sessionLink()?.getAttribute("href")).toBe("/session");

  // Analyze shows the saved Chess.com report again. The link comes back with it.
  fireEvent.click(screen.getByRole("button", { name: "Analyze" }));
  expect(sessionLink()).toBeNull();
  await waitFor(() => expect(sessionLink()).toBeTruthy());
  expect(runReport).not.toHaveBeenCalled();
});

test("a reopened report has no session link for a completed session", async () => {
  vi.mocked(reports.loadReport).mockResolvedValue(SAVED);
  vi.mocked(guests.loadGuest).mockResolvedValue({ ...GUEST, status: "completed" });
  render(<ReportClient initialSite="chesscom" initialUser="CCGuest" />);
  await screen.findByTestId("report-summary");
  expect(sessionLink()).toBeNull();
});

test("a saved report that loads after Analyze stays hidden, and so does its link", async () => {
  let load: (saved: reports.SavedReport) => void = () => {};
  vi.mocked(reports.loadReport).mockReturnValue(new Promise((resolve) => (load = resolve)));
  vi.mocked(guests.loadGuest).mockResolvedValue({ ...GUEST, provider: "lichess" });
  runUntilCancel();
  render(<ReportClient initialSite="lichess" initialUser="CCGuest" />);
  fireEvent.click(screen.getByRole("button", { name: "Analyze" }));
  await screen.findByRole("button", { name: "Cancel" });

  await act(async () => load({ ...SAVED, provider: "lichess" }));

  expect(screen.queryByTestId("report-summary")).toBeNull();
  expect(sessionLink()).toBeNull();
});

test("a full run drops the partial line, and a completed session gets no link", async () => {
  const save = vi.spyOn(reports, "saveReport").mockResolvedValue(true);
  const completed = { ...GUEST, provider: "lichess" as const, status: "completed" as const };
  vi.mocked(guests.loadGuest).mockResolvedValue(completed);
  let finish: () => void = () => {};
  runReport.mockImplementation(async (_name: string, deps: run.ReportDeps) => {
    const progress = {
      movesDone: 20,
      movesTotal: 40,
      gamesDone: 1,
      gamesTotal: 2,
      linesDone: 0,
      linesTotal: 0,
      partialReady: true,
    };
    deps.onUpdate?.({ kind: "analyzing", progress, partial: GOLDEN } as run.ReportState);
    await new Promise<void>((resolve) => (finish = resolve));
    return { kind: "done", report: GOLDEN, failedMoves: 0, guestMoves: [] };
  });
  render(<ReportClient initialSite="lichess" initialUser="" />);
  analyze("CCGuest");
  expect(await screen.findByTestId("report-partial-at")).toBeTruthy();

  await act(async () => finish());

  await waitFor(() => expect(save).toHaveBeenCalledTimes(2));
  await waitFor(() => expect(guests.loadGuest).toHaveBeenCalled());
  await act(async () => {});
  expect(screen.getByTestId("report-kind").dataset.kind).toBe("full");
  expect(screen.queryByTestId("report-partial-at")).toBeNull();
  expect(sessionLink()).toBeNull();
});

test("a second click before the engine cache opens starts one run only", async () => {
  let open: (value: undefined) => void = () => {};
  const opened = new Promise<undefined>((resolve) => {
    open = resolve;
  });
  // The cache stays closed until both clicks are done.
  const openCache = vi.spyOn(cache, "openEngineCache").mockReturnValue(opened);
  render(<ReportClient initialSite="lichess" initialUser="" />);

  analyze("first");
  analyze("second");
  expect(openCache).toHaveBeenCalledTimes(2);
  expect(runReport).not.toHaveBeenCalled();
  await act(async () => open(undefined));

  expect(runReport.mock.calls.map((call: unknown[]) => call[0])).toEqual(["second"]);
});

test("a save that ends after a new click leaves no note, and the report is still saved", async () => {
  let finish: (value: boolean) => void = () => {};
  const saving = new Promise<boolean>((resolve) => {
    finish = resolve;
  });
  const saveReport = vi.spyOn(reports, "saveReport").mockReturnValue(saving);
  runReport.mockResolvedValueOnce({
    kind: "done",
    report: GOLDEN,
    failedMoves: 0,
    guestMoves: [],
  });
  render(<ReportClient initialSite="lichess" initialUser="" />);
  analyze("first");
  await waitFor(() => expect(saveReport).toHaveBeenCalledTimes(1));

  analyze("second");
  await waitFor(() => expect(runReport).toHaveBeenCalledTimes(2));
  await act(async () => finish(true));

  expect(saveReport.mock.calls[0]![0].username).toBe("first");
  expect(screen.queryByTestId("report-saved")).toBeNull();
});

test("the username is required", () => {
  render(<ReportClient initialSite="lichess" initialUser="" />);
  expect(screen.getByLabelText<HTMLInputElement>("Lichess username").required).toBe(true);
});
