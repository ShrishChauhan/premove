import { createApiClient } from "@premove/api-client";

/** Whether this browser can get push, or the user's notification choice when it can. */
export type PushSupport = "unsupported" | NotificationPermission;

/**
 * How turning on reminders ended. `off` means the server has no VAPID keys. `dismissed` means
 * the user closed the browser prompt without a choice, so a later tap may ask again.
 */
export type PushResult = "on" | "denied" | "dismissed" | "off" | "error";

/** The service worker file, `web/public/sw.js`. */
export const SERVICE_WORKER_URL = "/sw.js";

/**
 * Reads whether this browser supports web push.
 *
 * iOS Safari has no `PushManager` outside an installed home screen app, so it is unsupported.
 *
 * @returns `"unsupported"`, or the current notification permission.
 */
export function pushSupport(): PushSupport {
  if (
    typeof navigator === "undefined" ||
    !("serviceWorker" in navigator) ||
    typeof globalThis.PushManager === "undefined" ||
    typeof globalThis.Notification === "undefined"
  ) {
    return "unsupported";
  }
  return Notification.permission;
}

// GET /push/key. A 404 means push is off on the server.
async function fetchKey(fetch: typeof globalThis.fetch | undefined, baseUrl: string) {
  const { data, response } = await createApiClient(baseUrl, fetch).GET("/push/key");
  if (data) return data.public_key;
  return response.status === 404 ? "off" : "error";
}

// pushManager.subscribe takes the key as bytes. The API sends base64url.
function keyBytes(base64url: string): Uint8Array<ArrayBuffer> {
  const base64 = base64url.replace(/-/g, "+").replace(/_/g, "/");
  const binary = atob(base64.padEnd(Math.ceil(base64.length / 4) * 4, "="));
  return Uint8Array.from(binary, (char) => char.charCodeAt(0));
}

/**
 * Compares a stored subscription's server key with the current one, byte by byte.
 *
 * @param stored - `subscription.options.applicationServerKey`. Some browsers leave it out.
 * @param key - The current server key as bytes.
 * @returns True when the bytes match, or when `stored` is null. A null key keeps the
 *   subscription: resubscribing on every end screen would fill the 5-device cap with endpoints.
 */
export function sameKey(stored: ArrayBuffer | null, key: Uint8Array): boolean {
  if (stored === null) return true;
  const bytes = new Uint8Array(stored);
  return bytes.length === key.length && bytes.every((byte, i) => byte === key[i]);
}

// Registers the worker, subscribes (or reuses the subscription) and saves it on the server.
async function subscribeAndSave(
  key: string,
  fetch: typeof globalThis.fetch | undefined,
  baseUrl: string,
): Promise<PushResult> {
  await navigator.serviceWorker.register(SERVICE_WORKER_URL);
  // subscribe needs an active worker. `ready` waits for it.
  const { pushManager } = await navigator.serviceWorker.ready;
  const applicationServerKey = keyBytes(key);
  let subscription = await pushManager.getSubscription();
  // A subscription made with an old server key fails every send. The server deletes the old
  // endpoint row when its next send answers 404 or 410.
  if (subscription && !sameKey(subscription.options.applicationServerKey, applicationServerKey)) {
    await subscription.unsubscribe();
    subscription = null;
  }
  subscription ??= await pushManager.subscribe({ userVisibleOnly: true, applicationServerKey });
  const { endpoint, keys } = subscription.toJSON();
  if (!endpoint || !keys?.p256dh || !keys.auth) return "error";
  const { response } = await createApiClient(baseUrl, fetch).PUT("/push/subscription", {
    // Only the fields the API takes. `toJSON()` also has `expirationTime`.
    body: { endpoint, keys: { p256dh: keys.p256dh, auth: keys.auth } },
  });
  return response.status === 204 ? "on" : "error";
}

/**
 * Turns on reminders for this browser. Call it from a tap: iOS asks only on a user gesture.
 *
 * Asks for permission before any network call. Safari drops the user gesture across an await,
 * so a fetch first can make the ask fail. The button shows only after `pushAvailable()` is true,
 * so a server with push off still never shows the browser prompt.
 *
 * @param fetch - Replaces the global fetch, for example in tests.
 * @param baseUrl - API base URL. The `/api` rewrite by default.
 * @returns The outcome. Never throws.
 */
export async function enablePush(
  fetch?: typeof globalThis.fetch,
  baseUrl = "/api",
): Promise<PushResult> {
  try {
    const permission = await Notification.requestPermission();
    if (permission !== "granted") return permission === "denied" ? "denied" : "dismissed";
    const key = await fetchKey(fetch, baseUrl);
    if (key === "off" || key === "error") return key;
    return await subscribeAndSave(key, fetch, baseUrl);
  } catch {
    return "error";
  }
}

/**
 * Saves the subscription again when permission is already granted.
 *
 * The browser may replace a subscription. The server upserts on the endpoint, so a repeat is
 * safe on every end screen.
 *
 * @param fetch - Replaces the global fetch, for example in tests.
 * @param baseUrl - API base URL. The `/api` rewrite by default.
 * @returns `"off"` without permission or server keys, otherwise the outcome. Never throws.
 */
export async function refreshPush(
  fetch?: typeof globalThis.fetch,
  baseUrl = "/api",
): Promise<PushResult> {
  if (pushSupport() !== "granted") return "off";
  try {
    const key = await fetchKey(fetch, baseUrl);
    if (key === "off" || key === "error") return key;
    return await subscribeAndSave(key, fetch, baseUrl);
  } catch {
    return "error";
  }
}

/**
 * Asks the server whether push is on, before the prompt shows its button.
 *
 * @param fetch - Replaces the global fetch, for example in tests.
 * @param baseUrl - API base URL. The `/api` rewrite by default.
 * @returns True when the server has VAPID keys. Never throws.
 */
export async function pushAvailable(
  fetch?: typeof globalThis.fetch,
  baseUrl = "/api",
): Promise<boolean> {
  try {
    const key = await fetchKey(fetch, baseUrl);
    return key !== "off" && key !== "error";
  } catch {
    return false;
  }
}
