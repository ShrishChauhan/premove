import type { Phase, Rate, SlideLeak } from "@premove/chess-core";

/** What a card says in place of a rate that rests on too few positions. */
export const NOT_ENOUGH = "Not enough data yet";

const NUMBER = new Intl.NumberFormat("en-US");

/**
 * Formats a whole number with thousands separators.
 *
 * @param value - The number.
 * @returns For example "1,402".
 */
export function count(value: number): string {
  return NUMBER.format(value);
}

/**
 * Gives a rate as a whole percent.
 *
 * @param rate - A rate from the report.
 * @returns For example "34%". Null when the sample is too small for a claim.
 */
export function percent(rate: Rate): string | null {
  if (!rate.enough || rate.total === 0) return null;
  const share = rate.share ?? rate.count / rate.total;
  return `${Math.round(share * 100)}%`;
}

/**
 * Gives the count and total a rate rests on.
 *
 * @param rate - A rate from the report.
 * @returns For example "120 of 350". The fallback text when the sample is too small.
 */
export function rateText(rate: Rate): string {
  if (!rate.enough) return NOT_ENOUGH;
  return `${count(rate.count)} of ${count(rate.total)}`;
}

/**
 * States the slow slide fact: games with a slide and where most of them start. Names no concept.
 *
 * @param slide - The slide leak from the report.
 * @returns For example "In 4 of your last 20 games your position slipped over several moves
 *   with no single big mistake, mostly in the middlegame." A tie between phases drops "mostly".
 */
export function slideText(slide: SlideLeak): string {
  const phases = Object.entries(slide.phases) as [Phase, number][];
  const top = Math.max(...phases.map(([, n]) => n));
  const leaders = phases.filter(([, n]) => n === top);
  const mostly = leaders.length === 1 ? `, mostly in the ${leaders[0]![0]}` : "";
  return (
    `In ${count(slide.games)} of your last ${count(slide.total)} games your position slipped ` +
    `over several moves with no single big mistake${mostly}.`
  );
}
