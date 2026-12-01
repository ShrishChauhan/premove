"use client";

import type { components } from "@premove/api-client";
import { useEffect, useRef, useState } from "react";

import { ItemPlayer } from "@/app/session/item-player";
import type { Engine } from "@/lib/engine/pool";
import { ENGINE_URL, startEngine } from "@/lib/engine/worker-engine";
import { itemEngine, type ItemEngine, type SearchKind } from "@/lib/session/engine";
import { toFen } from "@/lib/session/position";

type TodayItem = components["schemas"]["TodayItem"];
type AttemptBody = components["schemas"]["AttemptBody"];

function fixture(
  n: number,
  fields: Pick<TodayItem, "epd" | "kind" | "solution_uci"> & Partial<TodayItem>,
): TodayItem {
  return {
    item_id: `00000000-0000-0000-0000-${String(n).padStart(12, "0")}`,
    role: "core",
    rating: null,
    source: fields.kind === "puzzle" ? "lichess_puzzle" : "user_game",
    themes: [],
    concepts: [],
    ...fields,
  };
}

/** Six fixture items, one per player path. Every FEN holds both kings. */
const FIXTURES: TodayItem[] = [
  // A quiet opening move: not critical, so no why check.
  fixture(1, {
    epd: "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq -",
    kind: "better_move",
    solution_uci: ["e2e4"],
  }),
  // Ra8 mates: critical, so a correct solve gets the why check.
  fixture(2, {
    epd: "6k1/R4ppp/8/8/8/8/5PPP/6K1 w - -",
    kind: "better_move",
    solution_uci: ["a7a8"],
  }),
  // The game move f3 is not among the top 2, so the item shows three choices.
  fixture(3, {
    epd: "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq -",
    kind: "which_blunder",
    solution_uci: ["f2f3"],
  }),
  // 1. Re8+ Rxe8 2. Rxe8#: two user moves.
  fixture(4, {
    epd: "3r2k1/5ppp/8/8/8/8/4RPPP/4R1K1 w - -",
    kind: "puzzle",
    solution_uci: ["e2e8", "d8e8", "e1e8"],
    rating: 1200,
  }),
  // Rxd8+ takes a hanging queen.
  fixture(5, {
    epd: "3q2k1/5p1p/6p1/8/8/8/5PPP/3R2K1 w - -",
    kind: "anything_here",
    solution_uci: ["d1d8"],
  }),
  // The close item: Qc8 mates, Qc7 stalemates. No skip.
  fixture(6, {
    epd: "k7/8/1K6/2Q5/8/8/8/8 w - -",
    kind: "better_move",
    solution_uci: ["c5c8"],
    role: "close",
  }),
];

type Row = { item: string; item_ms: number; threat_ms: number; after_ms: number; total_ms: number };
/** `loadMs` is the engine load of this page. `fresh` is true when this run loaded it. */
type Measure = { loadMs: number; fresh: boolean; rows: Row[] };

// Searches that did not run (0 ms) stay out, so a mate or a game over does not pull it down.
function median(values: number[]): number {
  const sorted = values.filter((v) => v > 0).sort((a, b) => a - b);
  const mid = Math.floor(sorted.length / 2);
  if (sorted.length === 0) return 0;
  return sorted.length % 2 ? sorted[mid]! : (sorted[mid - 1]! + sorted[mid]!) / 2;
}

/**
 * The session lab: "Play" runs the fixtures in `ItemPlayer`, "Measure" times the searches.
 *
 * It owns the engine worker: it starts one on first use and ends it on unmount, as the
 * session page will.
 */
export function LabSessionClient() {
  const engineRef = useRef<{ engine: Engine; loadMs: number } | null>(null);
  const [player, setPlayer] = useState<ItemEngine | null>(null);
  const [index, setIndex] = useState(0);
  const [run, setRun] = useState(0);
  const [bodies, setBodies] = useState<AttemptBody[]>([]);
  const [measure, setMeasure] = useState<Measure | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(
    () => () => {
      engineRef.current?.engine.quit();
      engineRef.current = null;
    },
    [],
  );

  async function engine() {
    if (!engineRef.current) {
      const started = await startEngine(ENGINE_URL);
      engineRef.current = { engine: started, loadMs: started.loadMs };
      return { engine: started as Engine, loadMs: started.loadMs, fresh: true };
    }
    return { ...engineRef.current, fresh: false };
  }

  async function play() {
    setError(null);
    try {
      // A new adapter per run, so the memo of a past run does not skip searches.
      setPlayer(itemEngine((await engine()).engine));
      setIndex(0);
      setRun((n) => n + 1);
      setBodies([]);
    } catch (e) {
      setError(String(e));
    }
  }

  async function runMeasure() {
    setBusy(true);
    setError(null);
    try {
      const { engine: e, loadMs, fresh } = await engine();
      const rows: Row[] = [];
      for (const item of FIXTURES) {
        // A new adapter per item, so two fixtures in one position both search.
        const items = itemEngine(e);
        const ms = (kind: SearchKind) =>
          items.timings.filter((t) => t.kind === kind).reduce((sum, t) => sum + t.ms, 0);
        const fen = toFen(item.epd);
        const lines = await items.searchItem(fen);
        await items.searchThreat(fen);
        // A move off the best line, as a wrong move would be.
        const other = lines[1]?.uci ?? lines[0]?.uci;
        if (other) await items.searchAfter(fen, other);
        const row = {
          item_ms: ms("item"),
          threat_ms: ms("threat"),
          after_ms: ms("after"),
        };
        rows.push({
          item: `${item.item_id.slice(-1)} ${item.kind}`,
          ...row,
          total_ms: row.item_ms + row.threat_ms + row.after_ms,
        });
      }
      setMeasure({ loadMs, fresh, rows });
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  const current = FIXTURES[index];
  const columns = ["item_ms", "threat_ms", "after_ms", "total_ms"] as const;

  return (
    <main>
      <h1>Session lab</h1>
      <button type="button" onClick={play} disabled={busy}>
        Play
      </button>
      <button type="button" onClick={runMeasure} disabled={busy}>
        Measure
      </button>
      {error && <p role="status">{error}</p>}
      {player && current && (
        <ItemPlayer
          key={`${run}-${index}`}
          item={current}
          engine={player}
          onDone={(body) => {
            setBodies((list) => [...list, body]);
            setIndex((i) => i + 1);
          }}
        />
      )}
      {bodies.length > 0 && <pre data-testid="attempts">{JSON.stringify(bodies, null, 2)}</pre>}
      {measure && (
        <table>
          <caption>
            Engine load {Math.round(measure.loadMs)} ms ({measure.fresh ? "this run" : "earlier"}).
            Medians skip searches that did not run.
          </caption>
          <thead>
            <tr>
              <th>item</th>
              {columns.map((c) => (
                <th key={c}>{c}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {measure.rows.map((row) => (
              <tr key={row.item}>
                <td>{row.item}</td>
                {columns.map((c) => (
                  <td key={c}>{Math.round(row[c])}</td>
                ))}
              </tr>
            ))}
            <tr>
              <td>median</td>
              {columns.map((c) => (
                <td key={c}>{Math.round(median(measure.rows.map((r) => r[c])))}</td>
              ))}
            </tr>
          </tbody>
        </table>
      )}
    </main>
  );
}
