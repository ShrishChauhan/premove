import type { components } from "@premove/api-client";

type TodayItem = components["schemas"]["TodayItem"];
type RuleQuote = components["schemas"]["RuleQuote"];

/** The longest rule the API keeps, in characters (design row D17). */
export const RULE_MAX = 140;

/** What follows a played item: ask for a rule, quote one back, or nothing. */
export type RuleStep = { kind: "ask"; key: string } | { kind: "quote"; quote: RuleQuote };

/**
 * Names the user's rule with its date, such as "Your rule, Dec 2".
 *
 * @param savedAt - When the rule was saved, ISO.
 * @param now - The current time.
 * @param timeZone - The zone that decides the day. The browser's zone when left out.
 * @returns The label. A rule from another year adds the year.
 */
export function ruleLabel(savedAt: string, now: Date, timeZone?: string): string {
  const saved = new Date(savedAt);
  const year = new Intl.DateTimeFormat("en-US", { timeZone, year: "numeric" });
  const label = new Intl.DateTimeFormat("en-US", {
    timeZone,
    month: "short",
    day: "numeric",
    year: year.format(saved) === year.format(now) ? undefined : "numeric",
  }).format(saved);
  return `Your rule, ${label}`;
}

/**
 * Picks the rule step after a played item. A skipped or dropped item gets none.
 *
 * The ask needs a correct answer and shows once per card in a run. Otherwise a saved rule
 * for one of the item's cards is quoted back.
 *
 * @param item - The played item, with the rule fields the API set.
 * @param correct - The attempt counts as correct: no wrong move, no hint, no skip.
 * @param asked - Card keys already asked in this run.
 * @returns The step, or undefined.
 */
export function ruleStep(
  item: Pick<TodayItem, "rule_ask" | "rule_quote">,
  correct: boolean,
  asked: ReadonlySet<string>,
): RuleStep | undefined {
  if (correct && item.rule_ask && !asked.has(item.rule_ask)) {
    return { kind: "ask", key: item.rule_ask };
  }
  if (item.rule_quote) return { kind: "quote", quote: item.rule_quote };
  return undefined;
}
