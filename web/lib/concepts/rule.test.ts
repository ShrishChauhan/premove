import { describe, expect, it } from "vitest";

import { ruleLabel, ruleStep } from "@/lib/concepts/rule";

const QUOTE = {
  concept_key: "fork",
  text: "Look for two targets.",
  saved_at: "2026-12-02T18:30:00Z",
};

describe("ruleLabel", () => {
  it("names the month and day in the same year", () => {
    expect(ruleLabel("2026-12-02T18:30:00Z", new Date("2026-12-16T09:00:00Z"), "UTC")).toBe(
      "Your rule, Dec 2",
    );
  });

  it("adds the year for an older rule", () => {
    expect(ruleLabel("2025-12-02T18:30:00Z", new Date("2026-01-05T09:00:00Z"), "UTC")).toBe(
      "Your rule, Dec 2, 2025",
    );
  });

  it("uses the given zone for the day", () => {
    expect(
      ruleLabel("2026-12-02T20:00:00Z", new Date("2026-12-16T09:00:00Z"), "Asia/Kolkata"),
    ).toBe("Your rule, Dec 3");
  });
});

describe("ruleStep", () => {
  const none = new Set<string>();

  it("asks after a correct answer", () => {
    expect(ruleStep({ rule_ask: "fork", rule_quote: null }, true, none)).toEqual({
      kind: "ask",
      key: "fork",
    });
  });

  it("never asks after a wrong answer", () => {
    expect(ruleStep({ rule_ask: "fork", rule_quote: null }, false, none)).toBeUndefined();
  });

  it("asks once per card in a run", () => {
    expect(ruleStep({ rule_ask: "fork", rule_quote: null }, true, new Set(["fork"]))).toBe(
      undefined,
    );
  });

  it("quotes a saved rule after a correct or a wrong answer", () => {
    for (const correct of [true, false]) {
      expect(ruleStep({ rule_ask: null, rule_quote: QUOTE }, correct, none)).toEqual({
        kind: "quote",
        quote: QUOTE,
      });
    }
  });

  it("gives nothing without a rule field", () => {
    expect(ruleStep({ rule_ask: null, rule_quote: null }, true, none)).toBeUndefined();
  });
});
