import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import {
  formatClock,
  pauseClock,
  readClock,
  resumeClock,
  startClock,
  useItemClock,
} from "@/lib/session/clock";

test("a running clock counts from its start", () => {
  const clock = startClock(1_000);
  expect(readClock(clock, 1_000)).toBe(0);
  expect(readClock(clock, 4_500)).toBe(3_500);
});

test("pause then resume skips the paused span", () => {
  const paused = pauseClock(startClock(0), 2_000);
  expect(readClock(paused, 9_000)).toBe(2_000);
  const resumed = resumeClock(paused, 10_000);
  expect(readClock(resumed, 11_000)).toBe(3_000);
});

test("pausing twice and resuming twice change nothing", () => {
  const paused = pauseClock(startClock(0), 2_000);
  expect(pauseClock(paused, 5_000)).toEqual(paused);
  const running = startClock(0);
  expect(resumeClock(running, 5_000)).toEqual(running);
});

test("formatClock writes minutes and two-digit seconds", () => {
  expect(formatClock(0)).toBe("0:00");
  expect(formatClock(65_000)).toBe("1:05");
  expect(formatClock(59_999)).toBe("0:59");
  expect(formatClock(600_000)).toBe("10:00");
});

let visibility: DocumentVisibilityState = "visible";

function setVisibility(state: DocumentVisibilityState): void {
  visibility = state;
  document.dispatchEvent(new Event("visibilitychange"));
}

beforeEach(() => {
  vi.useFakeTimers();
  vi.setSystemTime(0);
  visibility = "visible";
  Object.defineProperty(document, "visibilityState", {
    configurable: true,
    get: () => visibility,
  });
});

afterEach(() => {
  vi.useRealTimers();
});

test("the hook reads 0 before it runs", () => {
  const { result } = renderHook(() => useItemClock(false));
  act(() => vi.advanceTimersByTime(5_000));
  expect(result.current.read()).toBe(0);
  expect(result.current.display).toBe("0:00");
});

test("the hook ticks the display once per second", () => {
  const { result } = renderHook(() => useItemClock(true));
  act(() => vi.advanceTimersByTime(3_000));
  expect(result.current.display).toBe("0:03");
  expect(result.current.read()).toBe(3_000);
});

test("a hidden span does not count", () => {
  const { result } = renderHook(() => useItemClock(true));
  act(() => vi.advanceTimersByTime(2_000));
  act(() => setVisibility("hidden"));
  act(() => vi.advanceTimersByTime(30_000));
  act(() => setVisibility("visible"));
  act(() => vi.advanceTimersByTime(1_000));
  expect(result.current.read()).toBe(3_000);
});

test("a hook that starts hidden waits for the tab to show", () => {
  visibility = "hidden";
  const { result } = renderHook(() => useItemClock(true));
  act(() => vi.advanceTimersByTime(5_000));
  act(() => setVisibility("visible"));
  act(() => vi.advanceTimersByTime(2_000));
  expect(result.current.read()).toBe(2_000);
});

test("the hook stops counting when running turns false", () => {
  const { result, rerender } = renderHook(({ running }) => useItemClock(running), {
    initialProps: { running: true },
  });
  act(() => vi.advanceTimersByTime(4_000));
  rerender({ running: false });
  act(() => vi.advanceTimersByTime(10_000));
  expect(result.current.read()).toBe(4_000);
  expect(result.current.display).toBe("0:04");
});
