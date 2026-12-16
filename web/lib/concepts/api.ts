import { type components, createApiClient } from "@premove/api-client";

/** The answer of `GET /concepts`: counts per category, then every card. */
export type Collection = components["schemas"]["ConceptCollection"];

/** One library card with the user's unlock. */
export type Card = components["schemas"]["ConceptCard"];

/** A met card's ladder step: met, practised or seen in your games. */
export type CardStep = components["schemas"]["CardStep"];

/** One of the four card categories. */
export type Category = components["schemas"]["ConceptCategory"];

/** The collection, or why there is none. */
export type CollectionResult = { ok: true; collection: Collection } | "signed-out" | "error";

/** Display names of the categories, in Collection order. */
export const CATEGORY_LABELS: Record<Category, string> = {
  tactics: "Tactics",
  middlegame: "Middlegame",
  endgame: "Endgame",
  practical: "Practical",
};

/**
 * Calls `GET /concepts` from the browser. The browser sends the session cookie.
 *
 * @param fetch - Replaces the global fetch, for example in tests.
 * @param baseUrl - API base URL. The `/api` rewrite by default.
 * @returns The collection, `"signed-out"` for a 401, or `"error"`. Never throws.
 */
export async function getCollection(
  fetch?: typeof globalThis.fetch,
  baseUrl = "/api",
): Promise<CollectionResult> {
  const client = createApiClient(baseUrl, fetch);
  try {
    const { data, response } = await client.GET("/concepts");
    if (data) return { ok: true, collection: data };
    return response.status === 401 ? "signed-out" : "error";
  } catch {
    return "error";
  }
}

/**
 * Calls `PUT /concepts/{key}/rule`: saves the user's own one-line rule (design row D17).
 *
 * @param key - The card key.
 * @param text - The rule. The API trims it to one plain line.
 * @param fetch - Replaces the global fetch, for example in tests.
 * @param baseUrl - API base URL. The `/api` rewrite by default.
 * @returns `"saved"`, or `"error"` for any failure. Never throws.
 */
export async function saveRule(
  key: string,
  text: string,
  fetch?: typeof globalThis.fetch,
  baseUrl = "/api",
): Promise<"saved" | "error"> {
  const client = createApiClient(baseUrl, fetch);
  try {
    const { data } = await client.PUT("/concepts/{key}/rule", {
      params: { path: { key } },
      body: { text },
    });
    return data ? "saved" : "error";
  } catch {
    return "error";
  }
}
