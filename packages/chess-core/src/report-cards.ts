import type { Center } from "./board-tags";
import type { MoveFacts } from "./report-facts";
import { criticalityRates, rate } from "./report-rates";
import type { Rate } from "./report-rates";
import type { Game } from "./types";

/** The game span, in days, that a play frequency needs. 50 games in 2 days say nothing per week. */
export const MIN_FREQUENCY_DAYS = 14;

/** An area of play the user rates and the report measures by its error rate. */
export type Area = "middlegame" | "endgame" | "sharp" | "time-pressure";

/** The areas in a fixed order. Ties between areas go to the earlier one. */
export const AREAS: Area[] = ["middlegame", "endgame", "sharp", "time-pressure"];

/** How often a user plays, as play days per week. */
export type Frequency = "most-days" | "few-days" | "weekly-or-less";

/** The 3 self-rating answers. Each is optional. */
export type SelfRating = { strongest?: Area; weakest?: Area; frequency?: Frequency };

/** Card 1. Each rate counts errors (inaccuracy or worse) among positions. */
export type StyleCard = {
  /** Error rate among positions with each center type. */
  centers: Record<Center, Rate>;
  /** Critical positions among positions with a criticality. */
  criticalShare: Rate;
};

/** Card 2. Moves without a clock leave every denominator. */
export type ClockCard = {
  /** Fast moves among critical moves with 30 s or more left. */
  rushedCritical: Rate;
  /** Slow moves among flexible moves. */
  slowFlexible: Rate;
  /** Blunders among moves with under 30 s left. */
  blundersLowClock: Rate;
  /** Blunders among moves with 30 s or more left. */
  blundersWithTime: Rate;
};

/** Play days per week. `daysPerWeek` and `bucket` are set only when `enough` is true. */
export type PlayFrequency = {
  enough: boolean;
  games: number;
  /** Days from the first game to the last. */
  spanDays: number;
  /** Distinct UTC days with a game. */
  playDays: number;
  daysPerWeek?: number;
  bucket?: Frequency;
};

/** Card 3: the self-rating next to the data. */
export type PerceptionCard = {
  /** Error rate among positions in each area. */
  areas: Record<Area, Rate>;
  /** The area with the lowest error rate, when at least 2 areas have enough data. */
  strongest?: Area;
  /** The area with the highest error rate, when at least 2 areas have enough data. */
  weakest?: Area;
  frequency: PlayFrequency;
  answers: SelfRating;
  /** Whether each answer agrees with the data. A key is absent when either side is missing. */
  match: { strongest?: boolean; weakest?: boolean; frequency?: boolean };
};

const DAY_MS = 86_400_000;
const CENTERS: Center[] = ["open", "closed", "mixed"];

const isError = (f: MoveFacts) => f.errorClass !== "good";
const errorRate = (positions: MoveFacts[]) =>
  rate(positions.filter(isError).length, positions.length);

const IN_AREA: Record<Area, (f: MoveFacts) => boolean> = {
  middlegame: (f) => f.phase === "middlegame",
  endgame: (f) => f.phase === "endgame",
  sharp: (f) => f.criticality === "critical",
  "time-pressure": (f) => f.clockBucket === "under-30s",
};

/**
 * Builds card 1: errors by center type and how sharp the games are.
 *
 * @param facts - The facts of the user's moves.
 * @returns The style card.
 */
export function styleCard(facts: MoveFacts[]): StyleCard {
  const centers = Object.fromEntries(
    CENTERS.map((c) => [c, errorRate(facts.filter((f) => f.center === c))]),
  ) as Record<Center, Rate>;
  return { centers, criticalShare: criticalityRates(facts).criticalShare };
}

/**
 * Builds card 2: time use on critical and flexible moves, and blunders by time left.
 *
 * @param facts - The facts of the user's moves.
 * @returns The clock card.
 */
export function clockCard(facts: MoveFacts[]): ClockCard {
  const { rushedCritical, slowFlexible } = criticalityRates(facts);
  const blunders = (positions: MoveFacts[]) =>
    rate(positions.filter((f) => f.errorClass === "blunder").length, positions.length);
  const timed = facts.filter((f) => f.clockBucket);
  return {
    rushedCritical,
    slowFlexible,
    blundersLowClock: blunders(timed.filter((f) => f.clockBucket === "under-30s")),
    blundersWithTime: blunders(timed.filter((f) => f.clockBucket !== "under-30s")),
  };
}

/**
 * Measures how often the user plays, from the game dates.
 *
 * @param games - The user's games.
 * @returns Distinct UTC play days per week. Under `MIN_FREQUENCY_DAYS` of span it says not
 *   enough data.
 */
export function playFrequency(games: Game[]): PlayFrequency {
  const times = games.map((g) => g.createdAt);
  const spanDays = times.length ? (Math.max(...times) - Math.min(...times)) / DAY_MS : 0;
  const playDays = new Set(times.map((t) => Math.floor(t / DAY_MS))).size;
  const base = { games: games.length, spanDays, playDays };
  if (spanDays < MIN_FREQUENCY_DAYS) return { enough: false, ...base };
  const daysPerWeek = playDays / (spanDays / 7);
  const bucket =
    daysPerWeek >= 4 ? "most-days" : daysPerWeek >= 1.5 ? "few-days" : "weekly-or-less";
  return { enough: true, ...base, daysPerWeek, bucket };
}

/**
 * Builds card 3: the user's self-rating next to the data.
 *
 * @param facts - The facts of the user's moves.
 * @param games - The user's games, for the play frequency.
 * @param answers - The self-rating. Empty when the user skipped it.
 * @returns The perception card.
 */
export function perceptionCard(
  facts: MoveFacts[],
  games: Game[],
  answers: SelfRating = {},
): PerceptionCard {
  const areas = Object.fromEntries(
    AREAS.map((a) => [a, errorRate(facts.filter(IN_AREA[a]))]),
  ) as Record<Area, Rate>;
  const ranked = AREAS.filter((a) => areas[a].enough);
  const share = (a: Area) => areas[a].share!;
  let strongest: Area | undefined;
  let weakest: Area | undefined;
  if (ranked.length >= 2) {
    strongest = ranked.reduce((best, a) => (share(a) < share(best) ? a : best));
    weakest = ranked.reduce((worst, a) => (share(a) > share(worst) ? a : worst));
    // Equal rates everywhere give no strongest or weakest area.
    if (share(strongest) === share(weakest)) strongest = weakest = undefined;
  }
  const frequency = playFrequency(games);
  const match: PerceptionCard["match"] = {};
  if (answers.strongest && strongest) match.strongest = answers.strongest === strongest;
  if (answers.weakest && weakest) match.weakest = answers.weakest === weakest;
  if (answers.frequency && frequency.bucket)
    match.frequency = answers.frequency === frequency.bucket;
  return { areas, strongest, weakest, frequency, answers, match };
}
