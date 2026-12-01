import type { components } from "@premove/api-client";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { ItemPlayerProps } from "@/app/session/item-player";
import { SessionClient } from "@/app/session/session-client";
import { runPending } from "@/lib/analysis/run-pending";
import { startEngine, type WorkerEngine } from "@/lib/engine/worker-engine";
import { browserImport } from "@/lib/import/run-import";
import * as api from "@/lib/session/api";
import { FOCUS } from "@/lib/session/focus";
import * as guest from "@/lib/session/guest-store";
import type { SyncCalls } from "@/lib/session/sync";

type TodayItem = components["schemas"]["TodayItem"];
type TodaySession = components["schemas"]["TodaySession"];

// The item player stands in as one button that ends the item.
vi.mock("@/app/session/item-player", () => ({
  ItemPlayer: ({ item, onDone }: ItemPlayerProps) => (
    <button
      type="button"
      onClick={() =>
        onDone(
          { item_id: item.item_id, correct: false, hints_used: 0, skipped: true, time_ms: 5 },
          { dropped: false },
        )
      }
    >
      Finish {item.item_id}
    </button>
  ),
}));

vi.mock("@/lib/engine/worker-engine", () => ({
  ENGINE_URL: "/engine/test.js",
  startEngine: vi.fn(),
}));

vi.mock("@/lib/import/run-import", () => ({ browserImport: vi.fn() }));
vi.mock("@/lib/analysis/run-pending", () => ({ runPending: vi.fn() }));

vi.mock("@/lib/session/api", () => ({
  fetchToday: vi.fn(),
  startSession: vi.fn(),
  saveAttempt: vi.fn(),
  completeSession: vi.fn(),
}));

// The real record helpers, with storage and the guest calls replaced.
vi.mock("@/lib/session/guest-store", async (actual) => ({
  ...(await actual<typeof import("@/lib/session/guest-store")>()),
  loadGuest: vi.fn(),
  guestCalls: vi.fn(),
}));

afterEach(cleanup);

let quit: ReturnType<typeof vi.fn>;

beforeEach(() => {
  vi.resetAllMocks();
  quit = vi.fn();
  vi.mocked(startEngine).mockResolvedValue(fakeEngine());
  vi.mocked(api.startSession).mockResolvedValue("ok");
  vi.mocked(api.saveAttempt).mockResolvedValue("ok");
  vi.mocked(api.completeSession).mockResolvedValue("ok");
  vi.mocked(browserImport).mockResolvedValue({ kind: "done", newGames: 0 });
  vi.mocked(runPending).mockResolvedValue({ kind: "done", done: 0, skipped: 0 });
});

function fakeEngine(): WorkerEngine {
  return { analyze: vi.fn(), quit, loadMs: 1 } as unknown as WorkerEngine;
}

function item(n: number, fields: Partial<TodayItem> = {}): TodayItem {
  return {
    item_id: `item-${n}`,
    epd: "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq -",
    kind: "better_move",
    role: "core",
    rating: null,
    solution_uci: ["e2e4"],
    source: "user_game",
    themes: [],
    concepts: [],
    ...fields,
  };
}

function today(fields: Partial<TodaySession> = {}): TodaySession {
  return {
    day: "2026-11-26",
    session_id: "session-1",
    status: "scheduled",
    items: [item(1, { kind: "puzzle", role: "warm_up" }), item(2)],
    ...fields,
  };
}

function answer(session: TodaySession) {
  vi.mocked(api.fetchToday).mockResolvedValue({ ok: true, session });
}

test.each([
  ["signed-out", "Sign in to train."],
  ["setup", "Finish setup first."],
  ["error", "Could not load today's session."],
] as const)("the %s answer shows its text", async (result, text) => {
  vi.mocked(api.fetchToday).mockResolvedValue(result);
  render(<SessionClient />);
  expect(await screen.findByText(text)).toBeTruthy();
  expect(startEngine).not.toHaveBeenCalled();
});

test.each([
  ["empty", "No session today yet. Play a few rated games on Lichess, then come back."],
  ["completed", "Today's session is done."],
  ["missed", "This session was missed."],
] as const)("a %s session shows its text and starts no engine", async (status, text) => {
  answer(today({ status, items: [] }));
  render(<SessionClient />);
  expect(await screen.findByText(text)).toBeTruthy();
  expect(screen.getByRole("link", { name: "Home" })).toBeTruthy();
  expect(startEngine).not.toHaveBeenCalled();
});

test("a load error offers a retry", async () => {
  vi.mocked(api.fetchToday).mockResolvedValueOnce("error");
  answer(today());
  render(<SessionClient />);
  fireEvent.click(await screen.findByRole("button", { name: "Try again" }));
  expect(await screen.findByRole("button", { name: "Start" })).toBeTruthy();
});

test("a started session shows Continue", async () => {
  answer(today({ status: "started" }));
  render(<SessionClient />);
  expect(await screen.findByRole("button", { name: "Continue" })).toBeTruthy();
});

test("start posts once, plays each item, then shows the end screen", async () => {
  answer(today());
  render(<SessionClient />);
  fireEvent.click(await screen.findByRole("button", { name: "Start" }));
  expect(await screen.findByText("Item 1 of 2")).toBeTruthy();
  await waitFor(() => expect(api.startSession).toHaveBeenCalledTimes(1));
  expect(api.startSession).toHaveBeenCalledWith("session-1");

  fireEvent.click(screen.getByRole("button", { name: "Finish item-1" }));
  expect(await screen.findByText("Item 2 of 2")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Finish item-2" }));

  expect(await screen.findByText("Session done")).toBeTruthy();
  // One puzzle miss and one better_move miss tie, so the warm-up kind wins.
  expect(screen.getByTestId("next-game-focus").textContent).toBe(FOCUS.puzzle);
  await waitFor(() => expect(api.completeSession).toHaveBeenCalledTimes(1));
  expect(api.saveAttempt).toHaveBeenCalledTimes(2);
  expect(api.startSession).toHaveBeenCalledTimes(1);
  expect(await screen.findByText("Results saved")).toBeTruthy();
});

test("a failed save shows the next item at once", async () => {
  vi.mocked(api.saveAttempt).mockReturnValue(new Promise(() => {}));
  answer(today());
  render(<SessionClient />);
  fireEvent.click(await screen.findByRole("button", { name: "Start" }));
  fireEvent.click(await screen.findByRole("button", { name: "Finish item-1" }));
  expect(await screen.findByText("Item 2 of 2")).toBeTruthy();
});

test("a save that keeps failing shows Retry on the end screen", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  try {
    vi.mocked(api.saveAttempt).mockResolvedValue("error");
    answer(today());
    render(<SessionClient />);
    fireEvent.click(await screen.findByRole("button", { name: "Start" }));
    fireEvent.click(await screen.findByRole("button", { name: "Finish item-1" }));
    fireEvent.click(await screen.findByRole("button", { name: "Finish item-2" }));
    await act(() => vi.advanceTimersByTimeAsync(8000));
    expect(await screen.findByText("Could not save your results.")).toBeTruthy();
    expect(api.completeSession).not.toHaveBeenCalled();

    vi.mocked(api.saveAttempt).mockResolvedValue("ok");
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    await waitFor(() => expect(api.completeSession).toHaveBeenCalledTimes(1));
  } finally {
    vi.useRealTimers();
  }
});

test("a failed engine load offers a retry", async () => {
  vi.mocked(startEngine).mockRejectedValueOnce(new Error("no worker"));
  answer(today());
  render(<SessionClient />);
  expect(await screen.findByText("The engine did not load.")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByRole("button", { name: "Start" })).toBeTruthy();
  expect(startEngine).toHaveBeenCalledTimes(2);
});

test("unmount quits the engine", async () => {
  answer(today());
  const { unmount } = render(<SessionClient />);
  await screen.findByRole("button", { name: "Start" });
  unmount();
  expect(quit).toHaveBeenCalledTimes(1);
});

test("an engine start that settles after unmount quits at once", async () => {
  let resolve: (engine: WorkerEngine) => void = () => {};
  vi.mocked(startEngine).mockReturnValue(new Promise((r) => (resolve = r)));
  answer(today());
  const { unmount } = render(<SessionClient />);
  await screen.findByText("Loading the engine");
  unmount();
  resolve(fakeEngine());
  await waitFor(() => expect(quit).toHaveBeenCalledTimes(1));
});

function guestRecord(status: guest.GuestRecord["status"] = "scheduled"): guest.GuestRecord {
  const plan = [1, 2].map((n) => ({
    id: `game000${n}:${n}:better_move`,
    role: n === 1 ? ("warm_up" as const) : ("core" as const),
    kind: "better_move" as const,
    epd: "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq -",
    solutionUci: ["e2e4"],
    gameId: `game000${n}`,
    ply: n,
  }));
  const record = guest.newGuestRecord("FakeUser", plan, "client-1", new Date());
  return { ...record, status };
}

function guestFakes(): SyncCalls {
  const calls = {
    start: vi.fn().mockResolvedValue("ok"),
    attempt: vi.fn().mockResolvedValue("ok"),
    complete: vi.fn().mockResolvedValue("ok"),
  };
  vi.mocked(guest.guestCalls).mockReturnValue(calls);
  return calls;
}

test("a guest with a saved session plays it on this device", async () => {
  vi.mocked(api.fetchToday).mockResolvedValue("signed-out");
  vi.mocked(guest.loadGuest).mockResolvedValue(guestRecord());
  const calls = guestFakes();
  render(<SessionClient />);
  fireEvent.click(await screen.findByRole("button", { name: "Start" }));
  fireEvent.click(await screen.findByRole("button", { name: "Finish game0001:1:better_move" }));
  fireEvent.click(await screen.findByRole("button", { name: "Finish game0002:2:better_move" }));

  expect(await screen.findByText("Session done")).toBeTruthy();
  await waitFor(() => expect(calls.complete).toHaveBeenCalledTimes(1));
  expect(calls.start).toHaveBeenCalledTimes(1);
  expect(calls.attempt).toHaveBeenCalledTimes(2);
  expect(api.startSession).not.toHaveBeenCalled();
  expect(await screen.findByText("Saved on this device")).toBeTruthy();
  const signIn = screen.getByRole("link", { name: "Sign in with Lichess to save this session" });
  expect(signIn.getAttribute("href")).toBe("/api/auth/lichess/start");
});

test("a started guest session shows Continue", async () => {
  vi.mocked(api.fetchToday).mockResolvedValue("signed-out");
  vi.mocked(guest.loadGuest).mockResolvedValue(guestRecord("started"));
  guestFakes();
  render(<SessionClient />);
  expect(await screen.findByRole("button", { name: "Continue" })).toBeTruthy();
});

test("a completed guest session asks for sign-in and starts no engine", async () => {
  vi.mocked(api.fetchToday).mockResolvedValue("signed-out");
  vi.mocked(guest.loadGuest).mockResolvedValue(guestRecord("completed"));
  render(<SessionClient />);
  expect(await screen.findByText("First session done")).toBeTruthy();
  expect(
    screen.getByRole("link", { name: "Sign in with Lichess to save this session" }),
  ).toBeTruthy();
  expect(startEngine).not.toHaveBeenCalled();
});

test.each([
  ["no guest record", undefined],
  ["a guest record with no items", { ...guestRecord(), items: [] }],
])("a visitor with %s gets sign-in and a report link", async (_, record) => {
  vi.mocked(api.fetchToday).mockResolvedValue("signed-out");
  vi.mocked(guest.loadGuest).mockResolvedValue(record);
  render(<SessionClient />);
  expect(await screen.findByText("Sign in to train.")).toBeTruthy();
  expect(screen.getByRole("link", { name: "Get your report" }).getAttribute("href")).toBe(
    "/report",
  );
  expect(startEngine).not.toHaveBeenCalled();
});

test("a signed-in session reads no guest record", async () => {
  answer(today());
  render(<SessionClient />);
  await screen.findByRole("button", { name: "Start" });
  expect(guest.loadGuest).not.toHaveBeenCalled();
});

async function playToEnd() {
  fireEvent.click(await screen.findByRole("button", { name: "Start" }));
  fireEvent.click(await screen.findByRole("button", { name: "Finish item-1" }));
  fireEvent.click(await screen.findByRole("button", { name: "Finish item-2" }));
  expect(await screen.findByText("Session done")).toBeTruthy();
}

test("a signed-in open imports once and starts no engine for it", async () => {
  answer(today({ status: "empty", items: [] }));
  render(<SessionClient />);
  await screen.findByText(/No session today yet/);
  await waitFor(() => expect(browserImport).toHaveBeenCalledTimes(1));
  expect(startEngine).not.toHaveBeenCalled();
  expect(runPending).not.toHaveBeenCalled();
});

test("a signed-out open imports nothing", async () => {
  vi.mocked(api.fetchToday).mockResolvedValue("signed-out");
  render(<SessionClient />);
  await screen.findByText("Sign in to train.");
  expect(browserImport).not.toHaveBeenCalled();
});

test("the end screen quits the session engine, then analyzes pending games once", async () => {
  vi.mocked(runPending).mockImplementation(async () => {
    expect(quit).toHaveBeenCalledTimes(1);
    return { kind: "done", done: 0, skipped: 0 };
  });
  answer(today());
  render(<SessionClient />);
  await playToEnd();

  await waitFor(() => expect(runPending).toHaveBeenCalledTimes(1));
  expect(await screen.findByText("Results saved")).toBeTruthy();
  expect(runPending).toHaveBeenCalledTimes(1);
  expect(browserImport).toHaveBeenCalledTimes(1);
});

test("a failed import never blocks the session", async () => {
  vi.mocked(browserImport).mockRejectedValue(new Error("boom"));
  answer(today());
  render(<SessionClient />);
  await playToEnd();
  expect(await screen.findByText("Results saved")).toBeTruthy();
});

test("a failed analysis never blocks the end screen", async () => {
  vi.mocked(runPending).mockRejectedValue(new Error("boom"));
  answer(today());
  render(<SessionClient />);
  await playToEnd();
  expect(await screen.findByText("Results saved")).toBeTruthy();
  expect(screen.getByTestId("next-game-focus")).toBeTruthy();
  expect(screen.getByRole("link", { name: "Home" })).toBeTruthy();
});

test("a guest end screen analyzes nothing", async () => {
  vi.mocked(api.fetchToday).mockResolvedValue("signed-out");
  vi.mocked(guest.loadGuest).mockResolvedValue(guestRecord());
  guestFakes();
  render(<SessionClient />);
  fireEvent.click(await screen.findByRole("button", { name: "Start" }));
  fireEvent.click(await screen.findByRole("button", { name: "Finish game0001:1:better_move" }));
  fireEvent.click(await screen.findByRole("button", { name: "Finish game0002:2:better_move" }));
  expect(await screen.findByText("Session done")).toBeTruthy();
  expect(runPending).not.toHaveBeenCalled();
  expect(browserImport).not.toHaveBeenCalled();
});
