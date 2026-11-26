"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { ItemPlayer } from "@/app/session/item-player";
import { ENGINE_URL, startEngine } from "@/lib/engine/worker-engine";
import {
  completeSession,
  fetchToday,
  saveAttempt,
  startSession,
  type TodayResult,
  type TodaySession,
} from "@/lib/session/api";
import { itemEngine, type ItemEngine } from "@/lib/session/engine";
import { type ItemResult, nextGameFocus } from "@/lib/session/focus";
import { createSync, type Sync, type SyncState } from "@/lib/session/sync";

type EngineState =
  { status: "loading" } | { status: "ready"; engine: ItemEngine } | { status: "failed" };
type Stage = "intro" | "playing" | "end";

const SIGN_IN = "/api/auth/lichess/start";

const SAVE_TEXT: Record<SyncState, string> = {
  saving: "Saving your results",
  saved: "Results saved",
  failed: "Could not save your results.",
  "signed-out": "Sign in to save your results.",
  refused: "The server did not accept these results.",
};

function Home() {
  return (
    <Link className="underline" href="/">
      Home
    </Link>
  );
}

// Only a scheduled or started session with an id has items to play.
function playable(session: TodaySession): session is TodaySession & { session_id: string } {
  const open = session.status === "scheduled" || session.status === "started";
  return open && session.session_id !== null && session.items.length > 0;
}

/**
 * Plays today's session: loads it, starts the engine, plays each item and shows the end screen.
 *
 * It owns the engine worker. It starts one only when today's session has items, and quits it on
 * unmount. Saves run in a serial queue (`createSync`), so play never waits on the network. A
 * started session replays from item 1. The API keeps the first saved attempt per item.
 */
export function SessionClient() {
  const [today, setToday] = useState<TodayResult | "loading">("loading");
  const [loadTry, setLoadTry] = useState(0);
  const [engine, setEngine] = useState<EngineState>({ status: "loading" });
  const [engineTry, setEngineTry] = useState(0);
  const [stage, setStage] = useState<Stage>("intro");
  const [index, setIndex] = useState(0);
  const [results, setResults] = useState<ItemResult[]>([]);
  const [save, setSave] = useState<SyncState>("saved");
  const sync = useRef<Sync | null>(null);

  useEffect(() => {
    let live = true;
    fetchToday().then((result) => live && setToday(result));
    return () => {
      live = false;
    };
  }, [loadTry]);

  const session = typeof today === "object" && playable(today.session) ? today.session : null;
  const hasItems = session !== null;

  useEffect(() => {
    if (!hasItems) return;
    let live = true;
    let started: { quit: () => void } | undefined;
    startEngine(ENGINE_URL).then(
      (worker) => {
        // A start that settles after unmount (or the dev double effect) quits at once.
        if (!live) return worker.quit();
        started = worker;
        setEngine({ status: "ready", engine: itemEngine(worker) });
      },
      () => live && setEngine({ status: "failed" }),
    );
    return () => {
      live = false;
      started?.quit();
    };
  }, [hasItems, engineTry]);

  if (today === "loading") return <p>Loading today&apos;s session</p>;
  if (today === "signed-out") {
    return (
      <>
        <p>Sign in to train.</p>
        <a className="underline" href={SIGN_IN}>
          Sign in with Lichess
        </a>
      </>
    );
  }
  if (today === "setup") {
    return (
      <>
        <p>Finish setup first.</p>
        <Link className="underline" href="/setup">
          Training settings
        </Link>
      </>
    );
  }
  const status = today === "error" ? "error" : today.session.status;
  if (status === "empty" || status === "completed" || status === "missed") {
    const text = {
      empty: "No session today yet. Play a few rated games on Lichess, then come back.",
      completed: "Today's session is done.",
      missed: "This session was missed.",
    }[status];
    return (
      <>
        <p>{text}</p>
        <Home />
      </>
    );
  }
  if (!session) {
    return (
      <>
        <p>Could not load today&apos;s session.</p>
        <button
          type="button"
          onClick={() => {
            setToday("loading");
            setLoadTry((n) => n + 1);
          }}
        >
          Try again
        </button>
      </>
    );
  }

  const { items, session_id: id } = session;

  function begin() {
    sync.current = createSync(
      {
        start: () => startSession(id),
        attempt: (body) => saveAttempt(id, body),
        complete: () => completeSession(id),
      },
      { onChange: setSave },
    );
    sync.current.start();
    setStage("playing");
  }

  if (stage === "end") {
    return (
      <>
        <h1>Session done</h1>
        <p data-testid="next-game-focus">{nextGameFocus(results)}</p>
        <p data-testid="save-state">{SAVE_TEXT[save]}</p>
        {save === "failed" && (
          <button type="button" onClick={() => sync.current?.retry()}>
            Retry
          </button>
        )}
        {save === "signed-out" && (
          <a className="underline" href={SIGN_IN}>
            Sign in with Lichess
          </a>
        )}
        <Home />
      </>
    );
  }

  const item = items[index];
  if (stage === "playing" && engine.status === "ready" && item) {
    return (
      <>
        <p>
          Item {index + 1} of {items.length}
        </p>
        <ItemPlayer
          key={item.item_id}
          item={item}
          engine={engine.engine}
          onDone={(body, { dropped }) => {
            sync.current?.attempt(body);
            const { kind, role } = item;
            const { correct, skipped } = body;
            setResults((list) => [...list, { kind, role, correct, skipped, dropped }]);
            if (index + 1 < items.length) return setIndex(index + 1);
            sync.current?.complete();
            setStage("end");
          }}
        />
      </>
    );
  }

  return (
    <>
      <p>
        Today&apos;s session: {items.length} {items.length === 1 ? "item" : "items"}
      </p>
      {engine.status === "failed" ? (
        <p>
          The engine did not load.{" "}
          <button
            type="button"
            onClick={() => {
              setEngine({ status: "loading" });
              setEngineTry((n) => n + 1);
            }}
          >
            Try again
          </button>
        </p>
      ) : engine.status === "loading" ? (
        <p>Loading the engine</p>
      ) : (
        <button type="button" onClick={begin}>
          {session.status === "started" ? "Continue" : "Start"}
        </button>
      )}
    </>
  );
}
