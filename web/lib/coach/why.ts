import type { components } from "@premove/api-client";
import type { Line } from "@premove/chess-core";
import { Chess } from "chess.js";

import type { Engine, SearchLimit } from "@/lib/engine/pool";
import { nullMoveFen } from "@/lib/session/null-move";
import { playUci } from "@/lib/session/position";

/** One extra searched position on the coach request. */
export type CoachPosition = components["schemas"]["CoachPosition"];
/** One forbid probe on the coach request. */
export type CoachForbid = components["schemas"]["CoachForbid"];

/** The API keeps at most this many plies of a line. */
const MAX_PV = 12;

/** What the coach request needs for threat and refutation facts (G2e3b). */
export type WhyProbes = { positions: CoachPosition[]; forbids: CoachForbid[] };

/**
 * Searches the probe positions behind the coach's threat and refutation facts.
 *
 * - Threat: after the move, the mover moves again (a null move). The API also needs the
 *   position after that free move, to see whether it wins material.
 * - Refutation: the position after the move, searched without the opponent's best reply.
 *
 * Prevention facts are held on the server (judge agreement under 98%), so their positions are
 * not searched. Searches run one at a time: the worker engine has one listener.
 *
 * @param engine - Any engine. Tests pass a fake.
 * @param fen - The position before the move.
 * @param moveUci - The played move.
 * @param reply - The engine's best line after the move. Its first move is the forbid target.
 * @param limit - The same limit as the before and after searches.
 * @returns The searched positions and forbid probes, in the request's shape.
 */
export async function whyProbes(
  engine: Engine,
  fen: string,
  moveUci: string,
  reply: string[],
  limit: SearchLimit,
): Promise<WhyProbes> {
  const after = new Chess(fen);
  if (!playUci(after, moveUci)) return { positions: [], forbids: [] };
  const afterFen = after.fen();
  const positions: CoachPosition[] = [];
  const forbids: CoachForbid[] = [];

  const free = nullMoveFen(afterFen);
  if (free) {
    const line = (await engine.analyze(free, limit, 1)).lines[0];
    if (line) {
      positions.push(toPosition(free, line));
      const threat = new Chess(free);
      const first = line.pv?.[0] ?? line.uci;
      if (playUci(threat, first)) {
        const next = (await engine.analyze(threat.fen(), limit, 1)).lines[0];
        if (next) positions.push(toPosition(threat.fen(), next));
      }
    }
  }

  const best = reply[0];
  const others = after
    .moves({ verbose: true })
    .map((m) => m.lan)
    .filter((uci) => uci !== best);
  if (best && others.length > 0 && others.length < after.moves().length) {
    const line = (await engine.analyze(afterFen, limit, 1, others)).lines[0];
    if (line) forbids.push({ ...toPosition(afterFen, line), move: best });
  }
  return { positions, forbids };
}

function toPosition(fen: string, line: Line): CoachPosition {
  const value = line.eval.kind === "mate" ? { mate: line.eval.mate } : { cp: line.eval.cp };
  return { fen, ...value, pv: (line.pv ?? [line.uci]).slice(0, MAX_PV) };
}
