"use client";

import type { Color } from "@premove/chess-core";
import { Chess } from "chess.js";
import { useEffect, useRef, useState } from "react";

import { Board } from "@/app/session/board";
import type { Maia } from "@/lib/maia/client";
import type { ItemEngine } from "@/lib/session/engine";
import { sharedMaia } from "@/lib/session/human-hint";
import {
  endWin,
  PARTNER_GAP,
  partnerMove,
  PLAY_OUT_MOVES,
  playMove,
  type PlayOut,
  playOutOver,
  playOutText,
  referenceFen,
  startPlayOut,
} from "@/lib/session/play-out";
import type { PlayItOutSent } from "@/lib/session/player";
import { sideToMove } from "@/lib/session/position";

/** Props of {@link PlayOutStep}. */
export type PlayOutProps = {
  /** The slide start. The user plays the side to move. */
  fen: string;
  /** The user's rating. The partner plays 200 above it. */
  elo: number;
  engine: ItemEngine;
  /** Called once with the report: declined, failed or done. */
  onDone: (sent: PlayItOutSent) => void;
  /** The Maia-2 client. Tests pass a fake. */
  maia?: () => Maia;
};

type Scores = { start: number; end: number; best: number };

// The user's win chance in `fen` from one depth 12 line. A finished game needs no search.
async function score(engine: ItemEngine, fen: string, user: Color): Promise<number> {
  const lines = new Chess(fen).isGameOver() ? [] : await engine.searchDeep(fen, 1);
  const win = endWin(fen, user, lines);
  if (win === undefined) throw new Error("No engine line");
  return win;
}

// The start score, then the score at the end of the best line from the start.
async function reference(engine: ItemEngine, fen: string, user: Color) {
  const lines = await engine.searchDeep(fen, 1);
  const start = endWin(fen, user, lines);
  if (!lines[0] || start === undefined) throw new Error("No engine line");
  return { start, best: await score(engine, referenceFen(fen, lines[0]), user) };
}

/**
 * Row G16: play the slide start out against Maia-2 at the user's rating plus 200.
 *
 * The offer comes first. The partner plays Maia-2's top move. Stockfish scores the start, the
 * end and the end of its own best line, one search at a time on the session queue. A failed
 * Maia-2 call or search ends the step as failed. The board swaps with no animation, so reduced
 * motion needs nothing.
 *
 * @param props - See {@link PlayOutProps}.
 * @returns The step.
 */
export function PlayOutStep(props: PlayOutProps) {
  const { fen, elo, engine, onDone, maia = sharedMaia } = props;
  const [game, setGame] = useState<PlayOut>();
  const [waiting, setWaiting] = useState(false);
  const [scores, setScores] = useState<Scores>();
  const pending = useRef<ReturnType<typeof reference>>(undefined);
  const live = useRef(true);
  useEffect(() => {
    live.current = true;
    return () => {
      live.current = false;
    };
  }, []);

  const fail = (moves: number) => {
    if (live.current) onDone({ outcome: "failed", moves });
  };

  const begin = () => {
    const first = startPlayOut(fen);
    pending.current = reference(engine, fen, first.user);
    // The finish awaits it again and reports a failure there.
    pending.current.catch(() => undefined);
    setGame(first);
  };

  const finish = async (last: PlayOut) => {
    setWaiting(true);
    try {
      const ref = await pending.current;
      if (!ref) throw new Error("No reference");
      const end = await score(engine, last.fen, last.user);
      if (live.current) setScores({ start: ref.start, end, best: ref.best });
    } catch {
      fail(last.userMoves);
    }
  };

  const move = async (uci: string) => {
    const mine = game && !waiting ? playMove(game, uci) : undefined;
    if (!mine) return;
    setGame(mine);
    if (playOutOver(mine)) return finish(mine);
    setWaiting(true);
    try {
      const result = await maia().predict(mine.fen, elo + PARTNER_GAP, elo);
      const reply = result.status === "ok" ? partnerMove(result.moves) : undefined;
      const next = reply ? playMove(mine, reply) : undefined;
      if (!next) return fail(mine.userMoves);
      if (!live.current) return;
      setGame(next);
      if (playOutOver(next)) return finish(next);
      setWaiting(false);
    } catch {
      fail(mine.userMoves);
    }
  };

  const text = !game
    ? `Play up to ${PLAY_OUT_MOVES} moves from here against a partner ${PARTNER_GAP} points above your rating.`
    : scores
      ? playOutText(scores.end, scores.best)
      : !waiting
        ? `Your move, ${game.userMoves + 1} of ${PLAY_OUT_MOVES}.`
        : playOutOver(game)
          ? "Scoring the game"
          : "Your partner is thinking";

  return (
    <section aria-labelledby="play-out-heading" className="flex flex-1 flex-col gap-3">
      <h2 id="play-out-heading" className="font-display text-2xl leading-tight">
        Play it out
      </h2>
      <Board
        fen={game?.fen ?? fen}
        orientation={sideToMove(fen)}
        lastMove={game?.moves[game.moves.length - 1]}
        onMove={game && !waiting ? (uci) => void move(uci) : undefined}
      />
      <p role="status" data-testid="play-out-step" className="card">
        {text}
      </p>
      {!game ? (
        <div className="mt-auto flex gap-2">
          <button type="button" className="btn-primary flex-1" onClick={begin}>
            Play it out
          </button>
          <button
            type="button"
            className="btn-secondary flex-1"
            onClick={() => onDone({ outcome: "declined", moves: 0 })}
          >
            Not now
          </button>
        </div>
      ) : (
        scores && (
          <button
            type="button"
            className="btn-primary mt-auto w-full"
            onClick={() =>
              onDone({
                outcome: "done",
                moves: game.userMoves,
                start_win: scores.start,
                end_win: scores.end,
                best_win: scores.best,
              })
            }
          >
            Continue
          </button>
        )
      )}
    </section>
  );
}
