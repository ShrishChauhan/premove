import type { CheckInAnswer, CheckInResult, Focus, FocusSaved, SaveResult } from "@/lib/focus/api";

/** The two check-in turns. */
export type Turn = "propose" | "ask";

/** Where the check-in is. Only actions that fit the phase change the state. */
export type CheckInState =
  | { name: "loading" }
  | { name: "error" }
  | { name: "signed-out" }
  | { name: "setup" }
  | { name: Turn; answer: CheckInAnswer; failed: boolean }
  | { name: "saving"; answer: CheckInAnswer; from: Turn; kind: Focus }
  | { name: "confirmed"; saved: FocusSaved };

/** Server answers and taps on the check-in page. */
export type CheckInAction =
  | { type: "loaded"; result: CheckInResult }
  | { type: "retry" }
  | { type: "other" }
  | { type: "pick"; kind: Focus }
  | { type: "saved"; result: SaveResult };

/** The state before the check-in loads. */
export const INITIAL: CheckInState = { name: "loading" };

/**
 * Tells whether `pick` of this kind is accepted now. In `propose` only the top proposal is.
 * The page checks it before it sends `PUT /focus`, so a double tap sends one request.
 *
 * @param state - The current state.
 * @param kind - The kind the user tapped.
 * @returns True when the pick starts a save.
 */
export function start(state: CheckInState, kind: Focus): boolean {
  if (state.name === "ask") return true;
  return state.name === "propose" && state.answer.proposals[0]?.kind === kind;
}

/**
 * The choices with no proposal, in round order. The ask turn lists them after the proposals,
 * so no kind shows twice.
 *
 * @param answer - The check-in answer.
 * @returns The remaining choices.
 */
export function otherChoices(answer: CheckInAnswer): CheckInAnswer["choices"] {
  const proposed = new Set(answer.proposals.map((proposal) => proposal.kind));
  return answer.choices.filter((choice) => !proposed.has(choice.kind));
}

/**
 * The check-in reducer. An action that does not fit the phase returns the same state.
 *
 * @param state - The current state.
 * @param action - What happened.
 * @returns The next state.
 */
export function checkIn(state: CheckInState, action: CheckInAction): CheckInState {
  switch (action.type) {
    case "loaded": {
      if (state.name !== "loading") return state;
      const { result } = action;
      if (typeof result === "string") return { name: result };
      return { name: result.answer.state, answer: result.answer, failed: false };
    }
    case "retry":
      return state.name === "error" ? INITIAL : state;
    case "other":
      return state.name === "propose"
        ? { name: "ask", answer: state.answer, failed: false }
        : state;
    case "pick":
      if (state.name !== "propose" && state.name !== "ask") return state;
      if (!start(state, action.kind)) return state;
      return { name: "saving", answer: state.answer, from: state.name, kind: action.kind };
    case "saved": {
      if (state.name !== "saving") return state;
      const { result } = action;
      if (result === "error") return { name: state.from, answer: state.answer, failed: true };
      if (typeof result === "string") return { name: result };
      return { name: "confirmed", saved: result.saved };
    }
  }
}
