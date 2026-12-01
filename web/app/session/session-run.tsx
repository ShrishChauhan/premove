"use client";

import type { components } from "@premove/api-client";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { AnalyzeOnOpen } from "@/app/analyze-on-open";
import { ItemPlayer } from "@/app/session/item-player";
import { PushPrompt } from "@/app/session/push-prompt";
import { ENGINE_URL, startEngine } from "@/lib/engine/worker-engine";
import { itemEngine, type ItemEngine } from "@/lib/session/engine";
import { type ItemResult, nextGameFocus } from "@/lib/session/focus";
import { createSync, type Sync, type SyncCalls, type SyncState } from "@/lib/session/sync";

type TodayItem = components["schemas"]["TodayItem"];
type EngineState =
  { status: "loading" } | { status: "ready"; engine: ItemEngine } | { status: "failed" };
type Stage = "intro" | "playing" | "end";

/** The Lichess sign-in route. */
export const SIGN_IN = "/api/auth/lichess/start";

const SAVE_TEXT: Record<SyncState, string> = {
  saving: "Saving your results",
  saved: "Results saved",
  failed: "Could not save your results.",
  "signed-out": "Sign in to save your results.",
  refused: "The server did not accept these results.",
};

/** The home link. */
export function Home() {
  return (
    <Link className="underline" href="/">
      Home
    </Link>
  );
}

/** Props of `SessionRun`. */
export type SessionRunProps = {
  /** The items in play order. At least one. */
  items: TodayItem[];
  /** True when the session was started before. The button then says Continue. */
  started: boolean;
  /** Where start, each attempt and complete are saved. */
  calls: SyncCalls;
  /** False for a guest. Saves then stay on this device until sign-in. */
  signedIn: boolean;
};

/** The sign-in link a guest sees after the session. */
export function GuestSignIn() {
  return (
    <a className="underline" href={SIGN_IN}>
      Sign in with Lichess to save this session
    </a>
  );
}

/**
 * Plays one session: starts the engine, plays each item and shows the end screen.
 *
 * It owns the engine worker. It starts one on mount and quits it on unmount. Saves run in a
 * serial queue (`createSync`), so play never waits on a save. A started session replays from
 * item 1. The end screen quits the engine first. A signed-in end screen then analyzes the
 * pending games once, with the engine pool.
 *
 * @param props - The component props.
 * @param props.items - The items in play order.
 * @param props.started - True when the session was started before.
 * @param props.calls - Where start, each attempt and complete are saved.
 * @param props.signedIn - False for a guest.
 */
export function SessionRun({ items, started, calls, signedIn }: SessionRunProps) {
  const [engine, setEngine] = useState<EngineState>({ status: "loading" });
  const [engineTry, setEngineTry] = useState(0);
  const [stage, setStage] = useState<Stage>("intro");
  const [index, setIndex] = useState(0);
  const [results, setResults] = useState<ItemResult[]>([]);
  const [save, setSave] = useState<SyncState>("saved");
  const sync = useRef<Sync | null>(null);
  const stopEngine = useRef(() => {});

  useEffect(() => {
    let live = true;
    let worker: { quit: () => void } | undefined;
    const stop = () => {
      worker?.quit();
      worker = undefined;
    };
    stopEngine.current = stop;
    startEngine(ENGINE_URL).then(
      (next) => {
        // A start that settles after unmount (or the dev double effect) quits at once.
        if (!live) return next.quit();
        worker = next;
        setEngine({ status: "ready", engine: itemEngine(next) });
      },
      () => live && setEngine({ status: "failed" }),
    );
    return () => {
      live = false;
      stop();
    };
  }, [engineTry]);

  function begin() {
    sync.current = createSync(calls, { onChange: setSave });
    sync.current.start();
    setStage("playing");
  }

  if (stage === "end") {
    return (
      <>
        <h1>Session done</h1>
        <p data-testid="next-game-focus">{nextGameFocus(results)}</p>
        <p data-testid="save-state">
          {!signedIn && save === "saved" ? "Saved on this device" : SAVE_TEXT[save]}
        </p>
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
        {!signedIn && <GuestSignIn />}
        {/* The import ran on open. Only the analysis runs here. */}
        {signedIn && <AnalyzeOnOpen importFirst={false} />}
        <PushPrompt signedIn={signedIn} />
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
            // Frees the worker before the end screen starts the analysis pool.
            stopEngine.current();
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
          {started ? "Continue" : "Start"}
        </button>
      )}
    </>
  );
}
