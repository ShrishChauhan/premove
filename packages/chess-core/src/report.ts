import { analysisJobs } from "./analysis-jobs";
import { userColor } from "./players";
import { clockCard, perceptionCard, styleCard } from "./report-cards";
import type { ClockCard, PerceptionCard, SelfRating, StyleCard } from "./report-cards";
import { moveFacts } from "./report-facts";
import type { AnalyzedMove } from "./report-facts";
import { leakCard } from "./report-leak";
import type { LeakCard, LeakId, LeakMove } from "./report-leak";
import type { Game } from "./types";
import { winChance } from "./win-chance";

/** What the report needs. Pass the analyses done so far for a partial report. */
export type ReportInput = {
  /** The Lichess username, any case. */
  username: string;
  /** Parsed games, in the order the report lists them. */
  games: Game[];
  /** The analyzed user moves. Jobs without an analysis leave the report. */
  analyses: AnalyzedMove[];
  /** The 3 self-rating answers. Optional. */
  selfRating?: SelfRating;
  /** Adds the slow slide leak to the leak card. Off by default. */
  slides?: boolean;
};

/** What the whole report rests on. */
export type ReportSample = {
  /** Games with at least one analyzed user move. */
  games: number;
  /** Analyzed user moves. */
  positions: number;
  engineMoves: number;
  lichessMoves: number;
};

/** Card 5: the data the share image shows. */
export type ShareCard = {
  username: string;
  games: number;
  positions: number;
  leak?: { id: LeakId; cost: number; moves: number };
};

/** The instant report: its sample and the five cards. */
export type Report = {
  username: string;
  sample: ReportSample;
  style: StyleCard;
  clock: ClockCard;
  perception: PerceptionCard;
  leak: LeakCard;
  share: ShareCard;
};

/**
 * Builds the instant report from games and move analyses.
 *
 * @param input - The username, games, analyses and the optional self-rating.
 * @returns The report. Games the user did not play are skipped.
 */
export function buildReport(input: ReportInput): Report {
  const { username, analyses, selfRating, slides } = input;
  const byMove = new Map(analyses.map((a) => [`${a.gameId}:${a.ply}`, a]));
  const played: Game[] = [];
  const moves: LeakMove[] = [];
  const sample: ReportSample = { games: 0, positions: 0, engineMoves: 0, lichessMoves: 0 };
  for (const game of input.games) {
    const color = userColor(game, username);
    if (!color) continue;
    played.push(game);
    let analyzed = 0;
    for (const job of analysisJobs(game, color)) {
      const analysis = byMove.get(`${job.gameId}:${job.ply}`);
      if (!analysis) continue;
      analyzed++;
      if (analysis.source === "engine") sample.engineMoves++;
      else sample.lichessMoves++;
      const best = analysis.lines?.[0]?.uci;
      const white = winChance(analysis.evalBefore, color);
      moves.push({
        ...moveFacts(game, job, analysis),
        fenBefore: job.fenBefore,
        uci: job.uci,
        best,
        winBefore: color === "white" ? white : 100 - white,
      });
    }
    if (analyzed) sample.games++;
  }
  sample.positions = moves.length;
  const leak = leakCard(moves, { slides });
  return {
    username,
    sample,
    style: styleCard(moves),
    clock: clockCard(moves),
    perception: perceptionCard(moves, played, selfRating),
    leak,
    share: shareCard(username, sample, leak),
  };
}

/**
 * Builds card 5 from the sample and the leak card.
 *
 * @param username - The username as the user typed it.
 * @param sample - The report sample.
 * @param leaks - The leak card.
 * @returns The share card. No leak qualifies: `leak` is undefined.
 */
export function shareCard(username: string, sample: ReportSample, leaks: LeakCard): ShareCard {
  const card: ShareCard = { username, games: sample.games, positions: sample.positions };
  if (leaks.leak) {
    const { id, cost, moves } = leaks.leak;
    card.leak = { id, cost, moves };
  }
  return card;
}
