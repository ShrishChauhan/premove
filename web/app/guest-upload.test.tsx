import type { Report } from "@premove/chess-core";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { GuestUpload } from "@/app/guest-upload";
import { NOT_AFFILIATED } from "@/lib/chesscom/copy";
import * as reports from "@/lib/report/store";
import * as guest from "@/lib/session/guest-store";
import * as upload from "@/lib/session/guest-upload";

const REPORT = { username: "FakeUser" } as unknown as Report;

const RECORD: guest.GuestRecord = {
  version: 1,
  clientId: "6f1c2a3b-4d5e-4f60-8a7b-9c0d1e2f3a4b",
  username: "FakeUser",
  createdAt: "2026-11-27T10:00:00.000Z",
  status: "completed",
  upload: "pending",
  items: [],
  attempts: [],
};

const SAVED: reports.SavedReport = {
  version: 1,
  username: "FakeUser",
  kind: "full",
  savedAt: "2026-11-27T10:00:00.000Z",
  report: REPORT,
};

let saveGuest: ReturnType<typeof vi.spyOn>;
let uploadGuest: ReturnType<typeof vi.spyOn>;

beforeEach(() => {
  vi.spyOn(guest, "loadGuest").mockResolvedValue(RECORD);
  vi.spyOn(reports, "loadReport").mockResolvedValue(SAVED);
  saveGuest = vi.spyOn(guest, "saveGuest").mockResolvedValue(true);
  uploadGuest = vi.spyOn(upload, "uploadGuest").mockResolvedValue("done");
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

test("uploads a pending record and saves it as done", async () => {
  render(<GuestUpload />);

  expect(await screen.findByText("Your first session is saved.")).toBeTruthy();
  expect(uploadGuest).toHaveBeenCalledWith(RECORD, REPORT);
  expect(saveGuest).toHaveBeenCalledWith({ ...RECORD, upload: "done" });
});

test("keeps a report of another player on the device", async () => {
  uploadGuest.mockResolvedValue("refused");

  render(<GuestUpload />);

  expect(
    await screen.findByText(
      "This report is for another Lichess player, so it stays on this device.",
    ),
  ).toBeTruthy();
  expect(saveGuest).toHaveBeenCalledWith({ ...RECORD, upload: "refused" });
});

test("leaves the record pending after an error, so the next open retries", async () => {
  uploadGuest.mockResolvedValue("error");

  render(<GuestUpload />);

  expect(await screen.findByTestId("guest-upload-status")).toBeTruthy();
  expect(saveGuest).not.toHaveBeenCalled();
});

test("sends nothing for an uploaded record", async () => {
  vi.mocked(guest.loadGuest).mockResolvedValue({ ...RECORD, upload: "done" });

  const { container } = render(<GuestUpload />);

  await waitFor(() => expect(guest.loadGuest).toHaveBeenCalled());
  expect(uploadGuest).not.toHaveBeenCalled();
  expect(container.textContent).toBe("");
});

test("sends nothing without a saved report", async () => {
  vi.mocked(reports.loadReport).mockResolvedValue(undefined);

  render(<GuestUpload />);

  await waitFor(() => expect(reports.loadReport).toHaveBeenCalledWith("FakeUser", "lichess"));
  expect(uploadGuest).not.toHaveBeenCalled();
});

test("keeps a Chess.com record pending until the user links the name", async () => {
  vi.mocked(guest.loadGuest).mockResolvedValue({ ...RECORD, provider: "chesscom" });
  uploadGuest.mockResolvedValue("waiting");

  render(<GuestUpload />);

  expect(
    await screen.findByText(
      "Link your Chess.com username on the Account page to keep your report.",
    ),
  ).toBeTruthy();
  expect(screen.getByText(NOT_AFFILIATED)).toBeTruthy();
  expect(reports.loadReport).toHaveBeenCalledWith("FakeUser", "chesscom");
  expect(saveGuest).not.toHaveBeenCalled();
});

test("asks a Lichess guest without a Lichess link to sign in with Lichess", async () => {
  uploadGuest.mockResolvedValue("waiting");

  render(<GuestUpload />);

  expect(await screen.findByText("Sign in with Lichess to keep your report.")).toBeTruthy();
  expect(reports.loadReport).toHaveBeenCalledWith("FakeUser", "lichess");
  expect(saveGuest).not.toHaveBeenCalled();
});
