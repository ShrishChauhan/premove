import { createApiClient } from "@premove/api-client";

export type ApiHealth = "ok" | "postgres-down" | "unreachable";

const TIMEOUT_MS = 3000;

// Calls GET /healthz. Never throws, so the status page always renders.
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
