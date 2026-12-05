"use client";

import type { Report } from "@premove/chess-core";
import Link from "next/link";
import { type FormEvent, useEffect, useRef, useState } from "react";

import { NOT_AFFILIATED } from "@/lib/chesscom/copy";
import { fetchChesscomGames } from "@/lib/chesscom/games";
import { poolSize } from "@/lib/engine/pool";
import { ENGINE_URL, startEngine } from "@/lib/engine/worker-engine";
import { fetchGames } from "@/lib/lichess/games";
import { type ReportError, type ReportState, runReport } from "@/lib/report/run-report";
import { loadReport, type Provider, saveReport, STORE_VERSION } from "@/lib/report/store";
import { type GuestMove, planGuest, withGuestClose } from "@/lib/session/guest-plan";
import {
  loadGuest,
  newClientId,
  newGuestRecord,
  saveGuest,
  shouldRebuild,
} from "@/lib/session/guest-store";

const SITES: Record<Provider, { name: string; fetchGames: typeof fetchGames }> = {
  lichess: { name: "Lichess", fetchGames },
  chesscom: {
    name: "Chess.com",
    fetchGames: (username, options) => fetchChesscomGames(username, options),
  },
};

function errorText(error: ReportError, site: string): string {
  switch (error) {
    case "unknown-user":
      return `No ${site} player has this username.`;
    case "no-games":
      return "This player has no finished standard games to analyze.";
    case "rate-limited":
      return `${site} is limiting requests. Try again in one minute.`;
    case "offline":
      return "You are offline. Connect to the internet and try again.";
    case "network":
      return `${site} did not answer. Try again.`;
    case "site-error":
      return `${site} sent an error. Try again later.`;
    case "engine-failed":
      return "The chess engine stopped. Reload the page and try again.";
  }
}

type Shown = { kind: "partial" | "full"; report: Report };

function statusText(state: ReportState | null, site: string): string {
  if (!state) return "Ready";
  switch (state.kind) {
    case "fetching":
      return `Fetching games from ${site}`;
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
 * The report flow without visual design: site choice, username form, progress, cancel, error
 * states, the partial and the full report as JSON. Reports are saved in IndexedDB.
 *
 * A saved full Chess.com report is shown again, with no new Chess.com request. Chess.com has
 * no server plan or cooldown in front of the guest report.
 *
 * @param props - The component props.
 * @param props.initialSite - The site from `?site=`.
 * @param props.initialUser - The username from `?user=`, empty when there is none.
 */
export function ReportClient({
  initialSite,
  initialUser,
}: {
  initialSite: Provider;
  initialUser: string;
}) {
  const [site, setSite] = useState<Provider>(initialSite);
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
      void loadReport(initialUser, initialSite).then((saved) => {
        if (!live || !saved) return;
        setShown({ kind: saved.kind, report: saved.report });
        setSaveNote("Saved on this device");
      });
    }
    return () => {
      live = false;
      abortRef.current?.abort();
    };
  }, [initialSite, initialUser]);

  function save(provider: Provider, name: string, kind: Shown["kind"], report: Report) {
    savingRef.current = savingRef.current.then(async () => {
      const saved = await saveReport({
        version: STORE_VERSION,
        provider,
        username: name,
        kind,
        savedAt: new Date().toISOString(),
        report,
      });
      setSaveNote(saved ? "Saved on this device" : "Not saved on this device");
    });
  }

  // Plans the first session from the full report. A started session is kept, as on the server.
  function saveSession(provider: Provider, name: string, moves: GuestMove[]) {
    savingRef.current = savingRef.current.then(async () => {
      let record = await loadGuest();
      if (shouldRebuild(record, name, provider)) {
        const items = withGuestClose(planGuest(moves, 10));
        const next = newGuestRecord(name, items, newClientId(), new Date(), provider);
        record = (await saveGuest(next)) ? next : undefined;
      }
      setGuestReady(!!record && record.items.length > 0);
    });
  }

  async function onAnalyze(event: FormEvent) {
    event.preventDefault();
    const name = username.trim();
    if (!name) return;
    const provider = site;
    window.history.replaceState(
      null,
      "",
      `/report?site=${provider}&user=${encodeURIComponent(name)}`,
    );
    setShown(null);
    setPartialAt(null);
    setSaveNote(null);
    setGuestReady(false);
    if (provider === "chesscom") {
      // A saved full report needs no new Chess.com request.
      const saved = await loadReport(name, provider);
      if (saved?.kind === "full") {
        setState(null);
        setShown({ kind: "full", report: saved.report });
        setSaveNote("Saved on this device");
        return;
      }
    }
    const controller = new AbortController();
    abortRef.current = controller;
    let partialShown = false;
    const final = await runReport(name, {
      fetchGames: SITES[provider].fetchGames,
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
        save(provider, name, "partial", next.partial);
      },
    });
    abortRef.current = null;
    if (final.kind === "done") {
      setShown({ kind: "full", report: final.report });
      save(provider, name, "full", final.report);
      saveSession(provider, name, final.guestMoves);
    }
  }

  const running = state?.kind === "fetching" || state?.kind === "analyzing";

  return (
    <main className="mx-auto flex max-w-3xl flex-col gap-4 p-6">
      <h1 className="text-3xl font-semibold">Report</h1>
      <form className="flex flex-wrap items-center gap-2" onSubmit={onAnalyze}>
        <fieldset className="flex w-full gap-3" disabled={running}>
          <legend className="sr-only">Site</legend>
          {(["lichess", "chesscom"] as const).map((value) => (
            <label key={value} className="flex items-center gap-1">
              <input
                type="radio"
                name="site"
                value={value}
                checked={site === value}
                onChange={() => {
                  setSite(value);
                  setState(null);
                }}
              />
              {SITES[value].name}
            </label>
          ))}
        </fieldset>
        <label htmlFor="username">{SITES[site].name} username</label>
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
      {site === "chesscom" && <p className="text-muted-foreground text-sm">{NOT_AFFILIATED}</p>}
      <p data-testid="report-status">{statusText(state, SITES[site].name)}</p>
      {state?.kind === "error" && (
        <p role="alert" data-testid="report-error">
          {errorText(state.error, SITES[site].name)}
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
