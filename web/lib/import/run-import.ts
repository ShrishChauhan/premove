import { fetchArchiveLines } from "@/lib/chesscom/games";
import {
  fetchImportPlan,
  type PlanResult,
  type Site,
  uploadLines,
  type UploadResult,
} from "@/lib/import/api";
import { fetchLines, type LinesResult } from "@/lib/lichess/games";

/**
 * How an import ended. `skipped` is quiet: the server refused (429, 404) or the site failed.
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
 * Imports the user's new games from one site through the browser: plan, games, one upload.
 *
 * The plan comes first, so the server's 5-minute cooldown also limits our calls to the site.
 * The games come from the user's own IP, so the server makes no site call. Zero lines still
 * upload, so the server moves the last import time.
 *
 * @param deps - The API calls, the site call and the cancel signal.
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

const READERS: Record<Site, typeof fetchLines> = {
  lichess: fetchLines,
  chesscom: fetchArchiveLines,
};

function siteImport(
  site: Site,
  signal: AbortSignal | undefined,
  fetch: typeof globalThis.fetch,
  baseUrl: string,
): Promise<ImportState> {
  return runImport({
    fetchPlan: (options) => fetchImportPlan({ ...options, site }, fetch, baseUrl),
    fetchLines: (username, options) => READERS[site](username, options, fetch),
    upload: (lines, options) => uploadLines(lines, { ...options, site }, fetch, baseUrl),
    signal,
  });
}

// Lichess first, then Chess.com. A done site wins, then an error, then a quiet skip.
function combine(first: ImportState, second: ImportState): ImportState {
  const done = [first, second].filter((state) => state.kind === "done");
  if (done.length) return { kind: "done", newGames: done.reduce((n, s) => n + s.newGames, 0) };
  if (second.kind === "skipped") return first;
  return second;
}

/**
 * Imports from Lichess, then from Chess.com, with the real API and site calls. Each user has
 * one site, so the other site's plan gets a 404 and skips quietly.
 *
 * @param signal - Cancels the import.
 * @param options - Test seams.
 * @param options.fetch - Replaces the global fetch for every call.
 * @param options.baseUrl - API base URL. The `/api` rewrite by default.
 * @returns How the import ended.
 */
export async function browserImport(
  signal?: AbortSignal,
  options: { fetch?: typeof globalThis.fetch; baseUrl?: string } = {},
): Promise<ImportState> {
  const { fetch = globalThis.fetch, baseUrl = "/api" } = options;
  const lichess = await siteImport("lichess", signal, fetch, baseUrl);
  if (lichess.kind === "signed-out" || lichess.kind === "cancelled") return lichess;
  return combine(lichess, await siteImport("chesscom", signal, fetch, baseUrl));
}
