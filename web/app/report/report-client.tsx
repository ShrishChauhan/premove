"use client";

import type { Report } from "@premove/chess-core";
import Link from "next/link";
import { type FormEvent, useEffect, useRef, useState } from "react";

import { poolSize } from "@/lib/engine/pool";
import { ENGINE_URL, startEngine } from "@/lib/engine/worker-engine";
import { fetchGames } from "@/lib/lichess/games";
import { type ReportError, type ReportState, runReport } from "@/lib/report/run-report";
import { loadReport, saveReport, STORE_VERSION } from "@/lib/report/store";
import { type GuestMove, planGuest, withGuestClose } from "@/lib/session/guest-plan";
import {
  loadGuest,
  newClientId,
  newGuestRecord,
  saveGuest,
  shouldRebuild,
} from "@/lib/session/guest-store";

const MESSAGES: Record<ReportError, string> = {
  "unknown-user": "No Lichess player has this username.",
  "no-games": "This player has no finished standard games to analyze.",
  "rate-limited": "Lichess is limiting requests. Try again in one minute.",
  offline: "You are offline. Connect to the internet and try again.",
  network: "Lichess did not answer. Try again.",
  "lichess-error": "Lichess sent an error. Try again later.",
  "engine-failed": "The chess engine stopped. Reload the page and try again.",
};

type Shown = { kind: "partial" | "full"; report: Report };

function statusText(state: ReportState | null): string {
  if (!state) return "Ready";
  switch (state.kind) {
    case "fetching":
      return "Fetching games from Lichess";
    case "analyzing": {
      const p = state.progress;
      const lines = p.linesTotal ? `, ${p.linesDone} of ${p.linesTotal} line searches` : "";
      return `Analyzing ${p.movesDone} of ${p.movesTotal} moves, ${p.gamesDone} of ${p.gamesTotal} games${lines}`;
    }
    case "done":
      return state.failedMoves ? `Done. ${state.failedMoves} moves failed` : "Done";
    case "error":
      return "Error";
    case "cancelled":
      return "Cancelled";
  }
}

/**
 * The report flow without visual design: username form, progress, cancel, error states,
 * the partial and the full report as JSON. Reports are saved in IndexedDB.
 *
 * @param props - The component props.
 * @param props.initialUser - The username from `?user=`, empty when there is none.
 */
export function ReportClient({ initialUser }: { initialUser: string }) {
  const [username, setUsername] = useState(initialUser);
  const [state, setState] = useState<ReportState | null>(null);
  const [shown, setShown] = useState<Shown | null>(null);
  const [partialAt, setPartialAt] = useState<string | null>(null);
  const [saveNote, setSaveNote] = useState<string | null>(null);
  const [guestReady, setGuestReady] = useState(false);
  const abortRef = useRef<AbortController | null>(null);
  // Saves run one after another, so a slow partial save never replaces the full report.
  const savingRef = useRef<Promise<void>>(Promise.resolve());

  useEffect(() => {
    let live = true;
    if (initialUser) {
      void loadReport(initialUser).then((saved) => {
        if (!live || !saved) return;
        setShown({ kind: saved.kind, report: saved.report });
        setSaveNote("Saved on this device");
      });
    }
    return () => {
      live = false;
      abortRef.current?.abort();
    };
  }, [initialUser]);

  function save(name: string, kind: Shown["kind"], report: Report) {
    savingRef.current = savingRef.current.then(async () => {
      const saved = await saveReport({
        version: STORE_VERSION,
        username: name,
        kind,
        savedAt: new Date().toISOString(),
        report,
      });
      setSaveNote(saved ? "Saved on this device" : "Not saved on this device");
    });
  }

  // Plans the first session from the full report. A started session is kept, as on the server.
  function saveSession(name: string, moves: GuestMove[]) {
    savingRef.current = savingRef.current.then(async () => {
      let record = await loadGuest();
      if (shouldRebuild(record, name)) {
        const items = withGuestClose(planGuest(moves, 10));
        const next = newGuestRecord(name, items, newClientId(), new Date());
        record = (await saveGuest(next)) ? next : undefined;
      }
      setGuestReady(!!record && record.items.length > 0);
    });
  }

  async function onAnalyze(event: FormEvent) {
    event.preventDefault();
    const name = username.trim();
    if (!name) return;
    window.history.replaceState(null, "", `/report?user=${encodeURIComponent(name)}`);
    setShown(null);
    setPartialAt(null);
    setSaveNote(null);
    setGuestReady(false);
    const controller = new AbortController();
    abortRef.current = controller;
    let partialShown = false;
    const final = await runReport(name, {
      fetchGames,
      createEngine: () => startEngine(ENGINE_URL),
      size: poolSize(navigator.hardwareConcurrency),
      isOnline: () => navigator.onLine,
      signal: controller.signal,
      onUpdate: (next) => {
        setState(next);
        if (next.kind !== "analyzing" || !next.partial || partialShown) return;
        partialShown = true;
        const { movesDone, movesTotal } = next.progress;
        setShown({ kind: "partial", report: next.partial });
        setPartialAt(`Partial report after ${movesDone} of ${movesTotal} moves`);
        save(name, "partial", next.partial);
      },
    });
    abortRef.current = null;
    if (final.kind === "done") {
      setShown({ kind: "full", report: final.report });
      save(name, "full", final.report);
      saveSession(name, final.guestMoves);
    }
  }

  const running = state?.kind === "fetching" || state?.kind === "analyzing";

  return (
    <main className="mx-auto flex max-w-3xl flex-col gap-4 p-6">
      <h1 className="text-3xl font-semibold">Report</h1>
      <form className="flex flex-wrap items-center gap-2" onSubmit={onAnalyze}>
        <label htmlFor="username">Lichess username</label>
        <input
          id="username"
          className="rounded border px-2 py-1"
          value={username}
          onChange={(event) => setUsername(event.target.value)}
        />
        <button type="submit" className="rounded border px-3 py-1" disabled={running}>
          Analyze
        </button>
        <button
          type="button"
          className="rounded border px-3 py-1"
          disabled={!running}
          onClick={() => abortRef.current?.abort()}
        >
          Cancel
        </button>
      </form>
      <p data-testid="report-status">{statusText(state)}</p>
      {state?.kind === "error" && (
        <p role="alert" data-testid="report-error">
          {MESSAGES[state.error]}
        </p>
      )}
      {partialAt && <p data-testid="report-partial-at">{partialAt}</p>}
      {saveNote && <p data-testid="report-saved">{saveNote}</p>}
      {guestReady && (
        <Link className="underline" href="/session">
          Play your first session
        </Link>
      )}
      {shown && (
        <>
          <p data-testid="report-kind">{shown.kind}</p>
          <pre data-testid="report-json" className="overflow-x-auto text-xs">
            {JSON.stringify(shown.report, null, 2)}
          </pre>
        </>
      )}
    </main>
  );
}
