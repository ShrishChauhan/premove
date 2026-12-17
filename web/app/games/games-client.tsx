"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { receiptHeader } from "@/app/game-receipt";
import { Board } from "@/app/session/board";
import { Home } from "@/app/session/session-run";
import { SignIn } from "@/app/sign-in";
import {
  type GameStrip,
  getStrips,
  type MoveTile,
  nextTile,
  olderBefore,
  openGame,
  ownerSide,
  type Seam,
  type StripsResult,
  tileLabel,
} from "@/lib/games/strips";

const DAY = new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric" });

const RESULTS: Record<GameStrip["result"], string> = { win: "Win", loss: "Loss", draw: "Draw" };

// One side of a seam: its date, the board after the move from the user's side, its line.
function Moment({ label, moment }: { label: string; moment: Seam["missed"] }) {
  return (
    <section className="flex flex-col gap-2">
      <h4 className="text-sm font-semibold">
        {label}, {DAY.format(new Date(moment.played_at))}
      </h4>
      <Board
        fen={moment.fen}
        orientation={ownerSide(moment.fen)}
        lastMove={moment.move_uci}
        disabled
      />
      <p className="text-sm leading-[1.45] text-pretty">{moment.text}</p>
    </section>
  );
}

// The panel under a strip. A mended tile shows both moments, Then and Later. A plain tile
// shows its move only. Escape and Close return focus to the tile.
function TilePanel(props: { id: string; tile: MoveTile; seam?: Seam; onClose: () => void }) {
  const { id, tile, seam, onClose } = props;
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => heading.current?.focus(), [tile]);
  return (
    <div
      role="dialog"
      aria-labelledby={id}
      className="bg-card flex flex-col gap-3 rounded-[14px] p-4"
      onKeyDown={(event) => {
        if (event.key === "Escape") onClose();
      }}
    >
      <h3 id={id} ref={heading} tabIndex={-1} className="text-[15px] font-semibold">
        Move {tile.move_number}, {tile.san}
      </h3>
      {seam && (
        <>
          <Moment label="Then" moment={seam.missed} />
          <Moment label="Later" moment={seam.held} />
        </>
      )}
      <button type="button" className="link self-start" onClick={onClose}>
        Close
      </button>
    </div>
  );
}

// One game: its header, then its tiles as a labelled list of buttons. Tab reaches each
// tile, the arrow keys move along the strip. A mended tile carries the seam, a static
// accent line. Every other tile is plain.
function GameStripView(props: {
  game: GameStrip;
  seams: Map<string, Seam>;
  onOpen: (gameId: string) => void;
}) {
  const { game, seams, onOpen } = props;
  const [picked, setPicked] = useState<number | null>(null);
  const tiles = useRef<(HTMLButtonElement | null)[]>([]);
  const speed = game.speed.replace("_", " ");
  const day = DAY.format(new Date(game.played_at));
  const tile = picked === null ? undefined : game.tiles[picked];

  function close() {
    const index = picked;
    setPicked(null);
    if (index !== null) tiles.current[index]?.focus();
  }

  return (
    <article className="flex flex-col gap-2">
      <h2 className="text-[15px] font-semibold">
        {receiptHeader(game)} · {RESULTS[game.result]}
      </h2>
      <ul aria-label={`Moves, ${speed}, ${day}`} className="flex flex-wrap gap-1.5">
        {game.tiles.map((move, index) => {
          const seam = move.seam ? seams.get(move.seam) : undefined;
          return (
            <li key={move.ply}>
              <button
                ref={(node) => {
                  tiles.current[index] = node;
                }}
                type="button"
                aria-label={tileLabel(move, seam)}
                aria-expanded={picked === index}
                aria-haspopup="dialog"
                className={seam ? "tile tile-seam" : "tile"}
                onClick={() => {
                  setPicked(index);
                  onOpen(game.id);
                }}
                onKeyDown={(event) => {
                  const next = nextTile(index, event.key, game.tiles.length);
                  if (next === null) return;
                  event.preventDefault();
                  tiles.current[next]?.focus();
                }}
              >
                {move.move_number}. {move.san}
              </button>
            </li>
          );
        })}
      </ul>
      {tile && (
        <TilePanel
          id={`panel-${game.id}`}
          tile={tile}
          seam={tile.seam ? seams.get(tile.seam) : undefined}
          onClose={close}
        />
      )}
    </article>
  );
}

/**
 * The games list (design row D22): the user's analyzed games, newest first, each with its
 * strip of move tiles. A Not yet move that a later rated game mended carries a seam. A tap
 * shows both moments. The first tap in a game logs one open. When the API offers it, a link
 * above the list starts the review of the newest game, a loss (row G13). Nothing animates, so
 * reduced motion needs nothing.
 */
export function GamesClient() {
  const [result, setResult] = useState<StripsResult | "loading">("loading");
  const [games, setGames] = useState<GameStrip[]>([]);
  const [seams, setSeams] = useState<Map<string, Seam>>(new Map());
  const [before, setBefore] = useState<string | null>(null);
  const [review, setReview] = useState<string | null>(null);
  const [loadTry, setLoadTry] = useState(0);
  const opened = useRef(new Set<string>());

  useEffect(() => {
    let live = true;
    getStrips().then((next) => {
      if (!live) return;
      setResult(next);
      if (typeof next === "string") return;
      setGames(next.answer.games);
      setReview(next.answer.review?.game_id ?? null);
      setSeams(new Map(next.answer.seams.map((seam) => [seam.id, seam])));
      setBefore(olderBefore(next.answer.games));
    });
    return () => {
      live = false;
    };
  }, [loadTry]);

  async function older() {
    if (!before) return;
    const next = await getStrips(before);
    if (typeof next === "string") return;
    setGames((shown) => [...shown, ...next.answer.games]);
    setSeams((shown) => new Map([...shown, ...next.answer.seams.map((s) => [s.id, s] as const)]));
    setBefore(olderBefore(next.answer.games));
  }

  function open(gameId: string) {
    if (opened.current.has(gameId)) return;
    opened.current.add(gameId);
    void openGame(gameId);
  }

  if (result === "loading") return <p>Loading your games</p>;
  if (result === "signed-out") {
    return (
      <>
        <p>Sign in to see your games.</p>
        <SignIn />
      </>
    );
  }
  if (result === "error") {
    return (
      <>
        <p>Could not load your games.</p>
        <button
          type="button"
          onClick={() => {
            setResult("loading");
            setLoadTry((n) => n + 1);
          }}
        >
          Try again
        </button>
      </>
    );
  }
  return (
    <>
      <Home />
      <h1>Your games</h1>
      {review && (
        <p>
          Your last game was a loss.{" "}
          <Link className="link" href={`/train?review=${review}`}>
            Review the critical moment, 2 minutes
          </Link>
        </p>
      )}
      {games.length === 0 && <p>No analyzed games yet. Open Premove after your next games.</p>}
      {games.map((game) => (
        <GameStripView key={game.id} game={game} seams={seams} onOpen={open} />
      ))}
      {before && (
        <button type="button" className="btn-secondary w-full" onClick={older}>
          Older games
        </button>
      )}
    </>
  );
}
