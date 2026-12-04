import { type components, createApiClient } from "@premove/api-client";

/** The signed-in user, as `GET /me` returns it. */
export type SignedInUser = components["schemas"]["Me"];

/** Who the visitor is: a user, nobody, or unknown because the API is down. */
export type MeResult = SignedInUser | "signed-out" | "unreachable";

const TIMEOUT_MS = 3000;

/**
 * Call `GET /me` with the visitor's cookie, on the Next.js server.
 *
 * Never throws, so the page always renders.
 *
 * @param baseUrl - API base URL, for example `http://127.0.0.1:8000`.
 * @param cookie - The request's `Cookie` header. Undefined skips the call.
 * @param fetch - Replaces the global fetch, for example in tests.
 * @returns The user, `"signed-out"` for no or a dead session, or `"unreachable"`.
 */
export async function getMe(
  baseUrl: string,
  cookie: string | undefined,
  fetch?: typeof globalThis.fetch,
): Promise<MeResult> {
  if (!cookie) return "signed-out";
  const client = createApiClient(baseUrl, fetch);
  try {
    const { data, response } = await client.GET("/me", {
      headers: { cookie },
      signal: AbortSignal.timeout(TIMEOUT_MS),
    });
    if (data) return data;
    return response.status === 401 ? "signed-out" : "unreachable";
  } catch {
    // Network error or timeout.
    return "unreachable";
  }
}

/**
 * The "Signed in as" line. Google users have no username, so it shows the email.
 *
 * @param me - The signed-in user.
 * @returns The line, or "Signed in" when the user has neither.
 */
export function signedInText(me: SignedInUser): string {
  const name = me.username ?? me.email;
  return name ? `Signed in as ${name}` : "Signed in";
}
