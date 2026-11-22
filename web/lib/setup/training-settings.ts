import { type components, createApiClient } from "@premove/api-client";

/** Cue time, session length, weekly target and timezone, as the API stores them. */
export type TrainingSettings = components["schemas"]["TrainingSettingsBody"];

/** The saved settings, or why there are none. */
export type SettingsResult = TrainingSettings | "not-set" | "signed-out" | "unreachable";

/** How a save ended. */
export type SaveResult = "saved" | "invalid" | "signed-out" | "error";

const TIMEOUT_MS = 3000;

/**
 * Call `GET /training-settings` with the visitor's cookie, on the Next.js server.
 *
 * Never throws, so the page always renders.
 *
 * @param baseUrl - API base URL, for example `http://127.0.0.1:8000`.
 * @param cookie - The request's `Cookie` header. Undefined skips the call.
 * @param fetch - Replaces the global fetch, for example in tests.
 * @returns The settings, `"not-set"` before the first save, `"signed-out"`, or `"unreachable"`.
 */
export async function getTrainingSettings(
  baseUrl: string,
  cookie: string | undefined,
  fetch?: typeof globalThis.fetch,
): Promise<SettingsResult> {
  if (!cookie) return "signed-out";
  const client = createApiClient(baseUrl, fetch);
  try {
    const { data, response } = await client.GET("/training-settings", {
      headers: { cookie },
      signal: AbortSignal.timeout(TIMEOUT_MS),
    });
    if (data) return data;
    if (response.status === 404) return "not-set";
    return response.status === 401 ? "signed-out" : "unreachable";
  } catch {
    // Network error or timeout.
    return "unreachable";
  }
}

/**
 * Save the settings with `PUT /training-settings`, from the browser.
 *
 * The browser sends the session cookie, since `/api` is on the web origin.
 *
 * @param values - The four settings. `cue_time` is "HH:MM".
 * @param fetch - Replaces the global fetch, for example in tests.
 * @param baseUrl - API base URL. The `/api` rewrite by default.
 * @returns `"saved"`, `"invalid"` for a 422, `"signed-out"` for a 401, or `"error"`.
 */
export async function saveTrainingSettings(
  values: TrainingSettings,
  fetch?: typeof globalThis.fetch,
  baseUrl = "/api",
): Promise<SaveResult> {
  const client = createApiClient(baseUrl, fetch);
  try {
    const { response } = await client.PUT("/training-settings", { body: values });
    if (response.ok) return "saved";
    if (response.status === 422) return "invalid";
    return response.status === 401 ? "signed-out" : "error";
  } catch {
    return "error";
  }
}

/**
 * The form's starting values.
 *
 * A new user gets 10 minutes, 4 days and the browser timezone. The cue time starts
 * empty, because the user picks their own cue. Legacy names such as "Asia/Calcutta"
 * stay as the browser reports them. The API accepts them.
 *
 * @param saved - The saved settings, or null before the first save.
 * @param browserTimezone - The browser's IANA timezone, if any.
 * @returns The values to show.
 */
export function initialValues(
  saved: TrainingSettings | null,
  browserTimezone: string | undefined,
): TrainingSettings {
  if (saved) return saved;
  return {
    cue_time: "",
    session_minutes: 10,
    weekly_target: 4,
    timezone: browserTimezone || "UTC",
  };
}

/**
 * The timezone choices: the browser's list plus the current value, sorted, no repeats.
 *
 * @param supported - Names from `Intl.supportedValuesOf("timeZone")`.
 * @param current - The value the form holds now.
 * @returns The sorted names.
 */
export function timezoneOptions(supported: readonly string[], current: string): string[] {
  return [...new Set([...supported, current])].sort();
}
