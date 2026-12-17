import { type components, createApiClient } from "@premove/api-client";

/** The answer of `GET /sessions/today`. */
export type TodaySession = components["schemas"]["TodaySession"];

/** The result of one item, as `POST /sessions/{id}/attempts` takes it. */
export type AttemptBody = components["schemas"]["AttemptBody"];

/** The idea a user named after a correct answer, as `POST /sessions/{id}/name` takes it. */
export type NameBody = components["schemas"]["NameBody"];

/**
 * Today's session, or why there is none. `setup` means the user has not finished setup (409).
 */
export type TodayResult = { ok: true; session: TodaySession } | "signed-out" | "setup" | "error";

/**
 * How a session post ended. `ok` covers a repeat (200). `refused` means the API will never
 * accept this call (404, 409, 422). `error` covers a 5xx or a network failure, so a retry may work.
 */
export type CallOutcome = "ok" | "signed-out" | "refused" | "error";

/**
 * Calls `GET /sessions/today` from the browser. The browser sends the session cookie.
 *
 * @param fetch - Replaces the global fetch, for example in tests.
 * @param baseUrl - API base URL. The `/api` rewrite by default.
 * @returns Today's session, `"signed-out"` for a 401, `"setup"` for a 409, or `"error"`.
 */
export async function fetchToday(
  fetch?: typeof globalThis.fetch,
  baseUrl = "/api",
): Promise<TodayResult> {
  const client = createApiClient(baseUrl, fetch);
  try {
    const { data, response } = await client.GET("/sessions/today");
    if (data) return { ok: true, session: data };
    if (response.status === 401) return "signed-out";
    return response.status === 409 ? "setup" : "error";
  } catch {
    return "error";
  }
}

/**
 * Calls `POST /sessions/card` (design row D10): today's session of one card, built on the first
 * call. Status `empty` means fewer than 4 positions of the idea exist.
 *
 * @param conceptKey - The card key.
 * @param fetch - Replaces the global fetch, for example in tests.
 * @param baseUrl - API base URL. The `/api` rewrite by default.
 * @returns The card session, `"signed-out"` for a 401, `"setup"` for a 409, or `"error"`.
 */
export async function startCardSession(
  conceptKey: string,
  fetch?: typeof globalThis.fetch,
  baseUrl = "/api",
): Promise<TodayResult> {
  const client = createApiClient(baseUrl, fetch);
  try {
    const { data, response } = await client.POST("/sessions/card", {
      body: { concept_key: conceptKey },
    });
    if (data) return { ok: true, session: data };
    if (response.status === 401) return "signed-out";
    return response.status === 409 ? "setup" : "error";
  } catch {
    return "error";
  }
}

/**
 * Calls `POST /sessions/loss-review` (row G13): today's review of one lost game, up to 2 critical
 * moments. Status `empty` means the game has no mistake or blunder. A 404 means no review is on
 * offer: the flag is off, the arm is control, or the game is not the user's loss.
 *
 * @param gameId - The lost game.
 * @param fetch - Replaces the global fetch, for example in tests.
 * @param baseUrl - API base URL. The `/api` rewrite by default.
 * @returns The review session, `"signed-out"` for a 401, `"setup"` for a 409, or `"error"`.
 */
export async function startLossReview(
  gameId: string,
  fetch?: typeof globalThis.fetch,
  baseUrl = "/api",
): Promise<TodayResult> {
  const client = createApiClient(baseUrl, fetch);
  try {
    const { data, response } = await client.POST("/sessions/loss-review", {
      body: { game_id: gameId },
    });
    if (data) return { ok: true, session: data };
    if (response.status === 401) return "signed-out";
    return response.status === 409 ? "setup" : "error";
  } catch {
    return "error";
  }
}

// Maps a post's status to its outcome. A thrown fetch never reaches here.
function outcome(status: number): CallOutcome {
  if (status === 200 || status === 201) return "ok";
  if (status === 401) return "signed-out";
  return [404, 409, 422].includes(status) ? "refused" : "error";
}

/**
 * Calls `POST /sessions/{session_id}/start`. A repeat for a started session is a no-op.
 *
 * @param sessionId - The id from today's session.
 * @param fetch - Replaces the global fetch, for example in tests.
 * @param baseUrl - API base URL. The `/api` rewrite by default.
 * @returns The outcome. Never throws.
 */
export async function startSession(
  sessionId: string,
  fetch?: typeof globalThis.fetch,
  baseUrl = "/api",
): Promise<CallOutcome> {
  const client = createApiClient(baseUrl, fetch);
  try {
    const { response } = await client.POST("/sessions/{session_id}/start", {
      params: { path: { session_id: sessionId } },
    });
    return outcome(response.status);
  } catch {
    return "error";
  }
}

/**
 * Calls `POST /sessions/{session_id}/attempts`. A repeat for the item keeps the first (200).
 *
 * @param sessionId - The id from today's session.
 * @param body - The item's result.
 * @param fetch - Replaces the global fetch, for example in tests.
 * @param baseUrl - API base URL. The `/api` rewrite by default.
 * @returns The outcome. Never throws.
 */
export async function saveAttempt(
  sessionId: string,
  body: AttemptBody,
  fetch?: typeof globalThis.fetch,
  baseUrl = "/api",
): Promise<CallOutcome> {
  const client = createApiClient(baseUrl, fetch);
  try {
    const { response } = await client.POST("/sessions/{session_id}/attempts", {
      params: { path: { session_id: sessionId } },
      body,
    });
    return outcome(response.status);
  } catch {
    return "error";
  }
}

/**
 * Calls `POST /sessions/{session_id}/name` (design row D21). A repeat answers as the first did.
 *
 * @param sessionId - The id from today's session.
 * @param body - The item and the picked card.
 * @param fetch - Replaces the global fetch, for example in tests.
 * @param baseUrl - API base URL. The `/api` rewrite by default.
 * @returns The outcome. Never throws.
 */
export async function nameIdea(
  sessionId: string,
  body: NameBody,
  fetch?: typeof globalThis.fetch,
  baseUrl = "/api",
): Promise<CallOutcome> {
  const client = createApiClient(baseUrl, fetch);
  try {
    const { response } = await client.POST("/sessions/{session_id}/name", {
      params: { path: { session_id: sessionId } },
      body,
    });
    return outcome(response.status);
  } catch {
    return "error";
  }
}

/**
 * Calls `POST /sessions/{session_id}/complete`. A repeat call is a no-op.
 *
 * @param sessionId - The id from today's session.
 * @param fetch - Replaces the global fetch, for example in tests.
 * @param baseUrl - API base URL. The `/api` rewrite by default.
 * @returns The outcome. `refused` if an item has no saved result. Never throws.
 */
export async function completeSession(
  sessionId: string,
  fetch?: typeof globalThis.fetch,
  baseUrl = "/api",
): Promise<CallOutcome> {
  const client = createApiClient(baseUrl, fetch);
  try {
    const { response } = await client.POST("/sessions/{session_id}/complete", {
      params: { path: { session_id: sessionId } },
    });
    return outcome(response.status);
  } catch {
    return "error";
  }
}
