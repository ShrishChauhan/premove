"use client";

import { useEffect, useState } from "react";

import { fetchPending, uploadAnalysis } from "@/lib/analysis/api";
import { type PendingState, runPending } from "@/lib/analysis/run-pending";
import { poolSize } from "@/lib/engine/pool";
import { ENGINE_URL, startEngine } from "@/lib/engine/worker-engine";
import { browserImport } from "@/lib/import/run-import";

type View = PendingState | { kind: "importing" };

function message(state: View): string | null {
  switch (state.kind) {
    case "importing":
      return "Importing new games";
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
 * Imports the signed-in user's new Lichess games, then analyzes pending games in the browser
 * and uploads the results.
 *
 * Runs once per mount. An import failure never blocks the analysis. Unmounting stops the
 * import and the engine.
 *
 * @param props - The component props.
 * @param props.importFirst - False skips the import, for a page that imported on open.
 */
export function AnalyzeOnOpen({ importFirst = true }: { importFirst?: boolean }) {
  const [state, setState] = useState<View | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    async function run() {
      if (importFirst) {
        setState({ kind: "importing" });
        // browserImport never throws. The catch guards the analysis anyway.
        await browserImport(signal).catch(() => undefined);
        if (signal.aborted) return;
      }
      await runPending({
        fetchPending: (limit, options) => fetchPending(limit, options),
        upload: (gameId, body, options) => uploadAnalysis(gameId, body, options),
        createEngine: () => startEngine(ENGINE_URL),
        size: poolSize(navigator.hardwareConcurrency),
        signal,
        onUpdate: setState,
      });
    }
    run().catch(() => setState({ kind: "error" }));
    return () => controller.abort();
  }, [importFirst]);

  const text = state && message(state);
  if (!text) return null;
  return <p data-testid="analysis-status">{text}</p>;
}
