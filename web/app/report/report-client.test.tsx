import type { Report } from "@premove/chess-core";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { ReportClient } from "@/app/report/report-client";
import { NOT_AFFILIATED } from "@/lib/chesscom/copy";
import * as run from "@/lib/report/run-report";
import * as reports from "@/lib/report/store";

const SAVED: reports.SavedReport = {
  version: reports.STORE_VERSION,
  provider: "chesscom",
  username: "CCGuest",
  kind: "full",
  savedAt: "2026-12-05T10:00:00.000Z",
  report: { username: "CCGuest" } as unknown as Report,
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
