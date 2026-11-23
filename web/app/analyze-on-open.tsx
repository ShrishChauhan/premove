"use client";

import { useEffect, useState } from "react";

import { fetchPending, uploadAnalysis } from "@/lib/analysis/api";
import { type PendingState, runPending } from "@/lib/analysis/run-pending";
import { poolSize } from "@/lib/engine/pool";
import { ENGINE_URL, startEngine } from "@/lib/engine/worker-engine";

function message(state: PendingState): string | null {
  switch (state.kind) {
    case "running":
      return `Analyzing new games: ${state.done} done`;
    case "done":
      return state.done || state.skipped ? `New games analyzed: ${state.done}` : null;
    case "signed-out":
      return "Sign in again to analyze new games.";
    case "error":
      return "New games could not be analyzed. They will be tried on your next visit.";
    case "cancelled":
      return null;
  }
}

/**
 * Analyzes the signed-in user's pending games in the browser and uploads the results.
 *
 * Runs once per page open. Leaving the page stops the engine.
 */
export function AnalyzeOnOpen() {
  const [state, setState] = useState<PendingState | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    void runPending({
      fetchPending: (limit, options) => fetchPending(limit, options),
      upload: (gameId, body, options) => uploadAnalysis(gameId, body, options),
      createEngine: () => startEngine(ENGINE_URL),
      size: poolSize(navigator.hardwareConcurrency),
      signal: controller.signal,
      onUpdate: setState,
    }).catch(() => setState({ kind: "error" }));
    return () => controller.abort();
  }, []);

  const text = state && message(state);
  if (!text) return null;
  return <p data-testid="analysis-status">{text}</p>;
}
