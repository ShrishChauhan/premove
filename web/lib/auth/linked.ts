import { type components, createApiClient } from "@premove/api-client";

/** One site account linked to the user, as `GET /linked-accounts` returns it. */
export type LinkedAccount = components["schemas"]["LinkedAccountOut"];

/** The Chess.com username format the API accepts. */
export const CHESSCOM_NAME = /^[A-Za-z0-9_-]{3,25}$/;

/** How a link request ended. */
export type LinkResult =
  { ok: true; account: LinkedAccount } | "invalid" | "conflict" | "signed-out" | "error";

const TIMEOUT_MS = 3000;

/**
 * Calls `GET /linked-accounts` with the visitor's cookie, on the Next.js server. Never throws.
 *
 * @param baseUrl - API base URL, for example `http://127.0.0.1:8000`.
 * @param cookie - The request's `Cookie` header.
 * @param fetch - Replaces the global fetch, for example in tests.
 * @returns The linked accounts, or `"unreachable"` for any failure.
 */
export async function getLinkedAccounts(
  baseUrl: string,
  cookie: string | undefined,
  fetch?: typeof globalThis.fetch,
): Promise<LinkedAccount[] | "unreachable"> {
  const client = createApiClient(baseUrl, fetch);
  try {
    const { data } = await client.GET("/linked-accounts", {
      headers: cookie ? { cookie } : {},
      signal: AbortSignal.timeout(TIMEOUT_MS),
    });
    return data ?? "unreachable";
  } catch {
    return "unreachable";
  }
}

/**
 * Calls `PUT /linked-accounts/chesscom` from the browser. The browser sends the session cookie.
 *
 * @param username - The Chess.com username.
 * @param fetch - Replaces the global fetch, for example in tests.
 * @param baseUrl - API base URL. The `/api` rewrite by default.
 * @returns The linked account, `"invalid"` (422), `"conflict"` (409, a Lichess user),
 *   `"signed-out"` (401) or `"error"`.
 */
export async function linkChesscom(
  username: string,
  fetch?: typeof globalThis.fetch,
  baseUrl = "/api",
): Promise<LinkResult> {
  const client = createApiClient(baseUrl, fetch);
  try {
    const { data, response } = await client.PUT("/linked-accounts/chesscom", {
      body: { username },
    });
    if (data) return { ok: true, account: data };
    const byStatus: Record<number, LinkResult> = {
      401: "signed-out",
      409: "conflict",
      422: "invalid",
    };
    return byStatus[response.status] ?? "error";
  } catch {
    return "error";
  }
}
