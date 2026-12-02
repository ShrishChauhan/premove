// The API names the session cookie per mode. Production uses the __Host- prefix,
// which needs Secure. Local dev runs on http, so it uses the plain name.
const SESSION_COOKIES = ["__Host-premove_session", "premove_session"] as const;

/** The part of the Next.js cookie store this helper reads. */
type CookieReader = { get(name: string): { value: string } | undefined };

/**
 * Return the Cookie header that forwards the session to the API, or undefined.
 * Reads both names, so a mode mismatch cannot break sign-in.
 * @param store The request cookies, from `cookies()` in next/headers.
 */
export function sessionCookieHeader(store: CookieReader): string | undefined {
  for (const name of SESSION_COOKIES) {
    const cookie = store.get(name);
    if (cookie) return `${name}=${cookie.value}`;
  }
  return undefined;
}
