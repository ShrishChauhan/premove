import { fetchImportPlan, type PlanResult, uploadLines, type UploadResult } from "@/lib/import/api";
import { fetchLines, type LinesResult } from "@/lib/lichess/games";

/**
 * How an import ended. `skipped` is quiet: the server refused (429, 404) or Lichess failed.
 * The next open tries again with the same window.
 */
export type ImportState =
  | { kind: "done"; newGames: number }
  | { kind: "skipped" }
  | { kind: "signed-out" }
  | { kind: "error" }
  | { kind: "cancelled" };

/** What the import calls. `browserImport` passes the real ones. Tests pass fakes. */
export type ImportDeps = {
  fetchPlan: (options: { signal?: AbortSignal }) => Promise<PlanResult>;
  fetchLines: (
    username: string,
    options: { max: number; since?: number; signal?: AbortSignal },
  ) => Promise<LinesResult>;
  upload: (lines: string[], options: { signal?: AbortSignal }) => Promise<UploadResult>;
  signal?: AbortSignal;
};

/**
 * Imports the user's new Lichess games through the browser: plan, export, one upload.
 *
 * The export comes from the user's own IP, so the server makes no Lichess call. Zero lines
 * still upload, so the server moves the last import time.
 *
 * @param deps - The API calls, the Lichess call and the cancel signal.
 * @returns How the import ended. It never throws.
 */
export async function runImport(deps: ImportDeps): Promise<ImportState> {
  const { signal } = deps;
  try {
    const plan = await deps.fetchPlan({ signal });
    if (plan === "skip") return { kind: "skipped" };
    if (plan === "signed-out" || plan === "error") return { kind: plan };
    const { username, max, since_ms } = plan.plan;
    const lines = await deps.fetchLines(username, {
      max,
      since: since_ms ?? undefined,
      signal,
    });
    if (!lines.ok) return { kind: "skipped" };
    const uploaded = await deps.upload(lines.lines, { signal });
    if (uploaded === "skip") return { kind: "skipped" };
    if (uploaded === "signed-out" || uploaded === "error") return { kind: uploaded };
    return { kind: "done", newGames: uploaded.newGames };
  } catch {
    return signal?.aborted ? { kind: "cancelled" } : { kind: "error" };
  }
}

/**
 * Runs `runImport` with the real API and Lichess calls.
 *
 * @param signal - Cancels the import.
 * @returns How the import ended.
 */
export function browserImport(signal?: AbortSignal): Promise<ImportState> {
  return runImport({
    fetchPlan: (options) => fetchImportPlan(options),
    fetchLines: (username, options) => fetchLines(username, options),
    upload: (lines, options) => uploadLines(lines, options),
    signal,
  });
}
