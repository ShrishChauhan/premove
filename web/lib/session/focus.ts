import type { components } from "@premove/api-client";

type Kind = components["schemas"]["StoredKind"];

/** How one item of the session ended. */
export type ItemResult = {
  kind: Kind;
  role: components["schemas"]["Role"];
  correct: boolean;
  skipped: boolean;
  /** True for a which-blunder item that no longer works. It is not a miss. */
  dropped: boolean;
};

/**
 * The focus cue for the next real game, as an if-then plan (design row D2). Hanging pieces
 * come first because a board detector can prove them in a game. `GET /focus/receipt` later
 * shows where the cue came up.
 */
export const FOCUS_CUE = {
  when: "When they move, ask: what does it attack?",
  then: "If it hits a piece of yours, save that piece before you plan your own move.",
};

/** The promise under the cue for a signed-in user, whose games import. */
export const RECEIPT_PROMISE =
  "Premove looks for it in your next game. After the import, Today shows one moment where it came up.";
