import { createApiClient } from "@premove/api-client";

/** API health as the status page shows it. */
export type ApiHealth = "ok" | "postgres-down" | "unreachable";

const TIMEOUT_MS = 3000;

/**
 * Call `GET /healthz` and map the answer to an {@link ApiHealth}.
 *
 * Never throws, so the status page always renders.
 *
 * @param baseUrl - API base URL, for example `http://127.0.0.1:8000`.
 * @param fetch - Replaces the global fetch, for example in tests.
 * @returns The API health.
 */
export async function getApiHealth(
  baseUrl: string,
  fetch?: typeof globalThis.fetch,
): Promise<ApiHealth> {
  const client = createApiClient(baseUrl, fetch);
  try {
    const { data, error } = await client.GET("/healthz", {
      signal: AbortSignal.timeout(TIMEOUT_MS),
    });
    if (data?.status === "ok") return "ok";
    // The API answers 503 with a body when Postgres is down.
    if (error?.postgres === "down") return "postgres-down";
    return "unreachable";
  } catch {
    // Network error or timeout.
    return "unreachable";
  }
}
