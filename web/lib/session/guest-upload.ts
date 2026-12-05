import { createApiClient } from "@premove/api-client";
import type { Report } from "@premove/chess-core";

import { providerOf } from "@/lib/report/store";
import type { GuestRecord } from "@/lib/session/guest-store";

// The API's 422 detail for a report about another player. Other 422s are validation errors.
const MISMATCH_DETAIL = "The report is for another player";

/**
 * How a guest upload ended. `done` covers a first upload (201) and a repeat (200).
 * `refused` means the report is for another player on its site (422), so it stays on the device.
 * `waiting` means the user has no account linked on the report site yet (409). The record
 * stays pending and the next open retries.
 * `error` covers any other status, any other 422 or a network failure, so the next open retries.
 */
export type UploadOutcome = "done" | "refused" | "waiting" | "signed-out" | "error";

/**
 * Calls `POST /guest-upload` with the guest's report and attempts. Sent once after sign-in.
 *
 * @param record - The guest record. Its client id makes a repeat upload store nothing.
 * @param report - The saved report for `record.username` on the record's site.
 * @param fetch - Replaces the global fetch, for example in tests.
 * @param baseUrl - API base URL. The `/api` rewrite by default.
 * @returns The outcome. Never throws.
 */
export async function uploadGuest(
  record: GuestRecord,
  report: Report,
  fetch?: typeof globalThis.fetch,
  baseUrl = "/api",
): Promise<UploadOutcome> {
  const client = createApiClient(baseUrl, fetch);
  // The item id is a browser key, so it stays here. The origin fields name the item.
  const attempts = record.attempts.map((a) => ({
    kind: a.kind,
    role: a.role,
    game_id: a.game_id,
    ply: a.ply,
    epd: a.epd,
    solution_uci: a.solution_uci,
    correct: a.correct,
    hints_used: a.hints_used,
    time_ms: a.time_ms,
    skipped: a.skipped,
  }));
  try {
    const { response, error } = await client.POST("/guest-upload", {
      body: {
        client_id: record.clientId,
        report: { ...report, provider: providerOf(record) },
        attempts,
      },
    });
    if (response.status === 200 || response.status === 201) return "done";
    if (response.status === 401) return "signed-out";
    if (response.status === 409) return "waiting";
    // A validation 422 has a detail list. It may pass after a schema fix, so it retries.
    const detail: unknown = (error as { detail?: unknown } | undefined)?.detail;
    return response.status === 422 && detail === MISMATCH_DETAIL ? "refused" : "error";
  } catch {
    return "error";
  }
}
