import type { components } from "@premove/api-client";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { ItemPlayerProps } from "@/app/session/item-player";
import { SessionClient } from "@/app/session/session-client";
import { startEngine, type WorkerEngine } from "@/lib/engine/worker-engine";
import * as api from "@/lib/session/api";
import { FOCUS } from "@/lib/session/focus";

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

vi.mock("@/lib/session/api", () => ({
  fetchToday: vi.fn(),
  startSession: vi.fn(),
  saveAttempt: vi.fn(),
  completeSession: vi.fn(),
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
