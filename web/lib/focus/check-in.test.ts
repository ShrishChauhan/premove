import { describe, expect, it } from "vitest";

import type { CheckInAnswer, FocusSaved } from "@/lib/focus/api";
import { type CheckInState, checkIn, INITIAL, otherChoices, start } from "@/lib/focus/check-in";

const CHOICES: CheckInAnswer["choices"] = [
  { kind: "conversion", label: "Convert winning positions" },
  { kind: "better_move", label: "Find the better move" },
  { kind: "which_blunder", label: "Spot the blunder" },
  { kind: "anything_here", label: "Anything here?" },
];

const PROPOSE: CheckInAnswer = {
  state: "propose",
  propose_text: ["You missed 4 wins.", "Work on converting this week?"],
  ask_text: ["Pick a focus."],
  proposals: [
    { kind: "which_blunder", label: "Spot the blunder", misses: 4, evidence: "4 blunders." },
    { kind: "conversion", label: "Convert winning positions", misses: 2, evidence: "2 wins." },
  ],
  choices: CHOICES,
  due: true,
  active: null,
  games: 20,
};

const ASK: CheckInAnswer = { ...PROPOSE, state: "ask", propose_text: [], proposals: [] };

const SAVED: FocusSaved = {
  kind: "which_blunder",
  label: "Spot the blunder",
  source: "proposed",
  starts_on: "2026-12-01",
  ends_on: "2026-12-07",
  confirm: "Focus set: Spot the blunder, until Mon Dec 7.",
};

const proposing: CheckInState = { name: "propose", answer: PROPOSE, failed: false };
const asking: CheckInState = { name: "ask", answer: ASK, failed: false };
const saving: CheckInState = {
  name: "saving",
  answer: PROPOSE,
  from: "propose",
  kind: "which_blunder",
};

describe("checkIn", () => {
  it.each([
    [PROPOSE, "propose"],
    [ASK, "ask"],
  ] as const)("loaded picks the first turn from state", (answer, name) => {
    expect(checkIn(INITIAL, { type: "loaded", result: { ok: true, answer } })).toEqual({
      name,
      answer,
      failed: false,
    });
  });

  it.each(["signed-out", "setup", "error"] as const)("loaded %s ends there", (result) => {
    expect(checkIn(INITIAL, { type: "loaded", result })).toEqual({ name: result });
  });

  it("other moves propose to ask", () => {
    expect(checkIn(proposing, { type: "other" })).toEqual({
      name: "ask",
      answer: PROPOSE,
      failed: false,
    });
  });

  it("other in ask changes nothing", () => {
    expect(checkIn(asking, { type: "other" })).toBe(asking);
  });

  it("pick of the top proposal in propose starts saving", () => {
    expect(checkIn(proposing, { type: "pick", kind: "which_blunder" })).toEqual(saving);
  });

  it("pick of another kind in propose changes nothing", () => {
    expect(checkIn(proposing, { type: "pick", kind: "conversion" })).toBe(proposing);
  });

  it("pick of any choice in ask starts saving", () => {
    expect(checkIn(asking, { type: "pick", kind: "anything_here" })).toEqual({
      name: "saving",
      answer: ASK,
      from: "ask",
      kind: "anything_here",
    });
  });

  it("pick while saving changes nothing", () => {
    expect(checkIn(saving, { type: "pick", kind: "which_blunder" })).toBe(saving);
  });

  it("saved ok reaches confirmed", () => {
    expect(checkIn(saving, { type: "saved", result: { ok: true, saved: SAVED } })).toEqual({
      name: "confirmed",
      saved: SAVED,
    });
  });

  it("saved error returns to the same turn with failed", () => {
    expect(checkIn(saving, { type: "saved", result: "error" })).toEqual({
      ...proposing,
      failed: true,
    });
    const fromAsk: CheckInState = { ...saving, answer: ASK, from: "ask" };
    expect(checkIn(fromAsk, { type: "saved", result: "error" })).toEqual({
      ...asking,
      failed: true,
    });
  });

  it.each(["signed-out", "setup"] as const)("saved %s ends there", (result) => {
    expect(checkIn(saving, { type: "saved", result })).toEqual({ name: result });
  });

  it("a new pick clears failed", () => {
    const failed: CheckInState = { ...proposing, failed: true };
    expect(checkIn(failed, { type: "other" })).toEqual({ ...asking, answer: PROPOSE });
  });

  it("retry works only from error", () => {
    expect(checkIn({ name: "error" }, { type: "retry" })).toEqual(INITIAL);
    expect(checkIn(proposing, { type: "retry" })).toBe(proposing);
  });

  it("saved outside saving changes nothing", () => {
    expect(checkIn(proposing, { type: "saved", result: { ok: true, saved: SAVED } })).toBe(
      proposing,
    );
  });
});

describe("otherChoices", () => {
  it("drops proposed kinds and keeps round order", () => {
    expect(otherChoices(PROPOSE).map((c) => c.kind)).toEqual(["better_move", "anything_here"]);
  });

  it("keeps every choice when nothing is proposed", () => {
    expect(otherChoices(ASK)).toEqual(CHOICES);
  });
});

describe("start", () => {
  it("matches the accepted picks", () => {
    expect(start(proposing, "which_blunder")).toBe(true);
    expect(start(proposing, "conversion")).toBe(false);
    expect(start(asking, "conversion")).toBe(true);
    expect(start(saving, "which_blunder")).toBe(false);
    expect(start(INITIAL, "conversion")).toBe(false);
  });
});
