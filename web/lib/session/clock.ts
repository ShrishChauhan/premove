"use client";

import { useCallback, useEffect, useRef, useState } from "react";

/** An item clock. `since` is the time it last started, or null while paused. */
export type Clock = { elapsedMs: number; since: number | null };

/**
 * Starts a clock.
 *
 * @param now - The current time in ms.
 * @returns A running clock at 0.
 */
export function startClock(now: number): Clock {
  return { elapsedMs: 0, since: now };
}

/**
 * Pauses a clock.
 *
 * @param clock - The clock.
 * @param now - The current time in ms.
 * @returns The paused clock. A paused clock comes back unchanged.
 */
export function pauseClock(clock: Clock, now: number): Clock {
  if (clock.since === null) return clock;
  return { elapsedMs: clock.elapsedMs + now - clock.since, since: null };
}

/**
 * Resumes a paused clock.
 *
 * @param clock - The clock.
 * @param now - The current time in ms.
 * @returns The running clock. A running clock comes back unchanged.
 */
export function resumeClock(clock: Clock, now: number): Clock {
  if (clock.since !== null) return clock;
  return { elapsedMs: clock.elapsedMs, since: now };
}

/**
 * Reads a clock.
 *
 * @param clock - The clock.
 * @param now - The current time in ms.
 * @returns The counted ms, without paused spans.
 */
export function readClock(clock: Clock, now: number): number {
  return clock.elapsedMs + (clock.since === null ? 0 : now - clock.since);
}

/**
 * Writes ms as minutes and seconds.
 *
 * @param ms - A duration.
 * @returns `m:ss`, for example "1:05". Seconds round down.
 */
export function formatClock(ms: number): string {
  const seconds = Math.floor(ms / 1000);
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}

/**
 * Runs the item clock. It counts while `running` is true and the tab is visible.
 * The clock starts the first time `running` turns true.
 *
 * @param running - True while the board accepts moves.
 * @returns `display` as `m:ss`, updated once per second, and `read()` for whole ms.
 */
export function useItemClock(running: boolean): { display: string; read: () => number } {
  const clock = useRef<Clock | null>(null);
  const [display, setDisplay] = useState(formatClock(0));

  useEffect(() => {
    if (!running) return;
    const visible = () => document.visibilityState !== "hidden";
    const now = Date.now();
    const current = clock.current ?? { elapsedMs: 0, since: null };
    clock.current = visible() ? resumeClock(current, now) : current;

    const onVisibility = () => {
      if (!clock.current) return;
      const at = Date.now();
      clock.current = visible() ? resumeClock(clock.current, at) : pauseClock(clock.current, at);
    };
    const show = () => {
      if (clock.current) setDisplay(formatClock(readClock(clock.current, Date.now())));
    };
    document.addEventListener("visibilitychange", onVisibility);
    const timer = setInterval(show, 1000);
    return () => {
      document.removeEventListener("visibilitychange", onVisibility);
      clearInterval(timer);
      if (clock.current) clock.current = pauseClock(clock.current, Date.now());
      show();
    };
  }, [running]);

  const read = useCallback(
    () => (clock.current ? Math.round(readClock(clock.current, Date.now())) : 0),
    [],
  );
  return { display, read };
}
