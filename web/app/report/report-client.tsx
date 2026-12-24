"use client";

import type { Report } from "@premove/chess-core";
import Link from "next/link";
import { type FormEvent, useEffect, useRef, useState, useSyncExternalStore } from "react";

import { ReportCards } from "@/app/report/report-cards";
import { NOT_AFFILIATED } from "@/lib/chesscom/copy";
import { fetchChesscomGames } from "@/lib/chesscom/games";
import { cachedEngine } from "@/lib/engine/cache";
import { openEngineCache } from "@/lib/engine/cache-store";
import { poolSize } from "@/lib/engine/pool";
import { ENGINE_URL, startEngine } from "@/lib/engine/worker-engine";
import { fetchGames } from "@/lib/lichess/games";
import { type ReportError, type ReportState, runReport } from "@/lib/report/run-report";
import {
  loadReport,
  type Provider,
  type SavedReport,
  saveReport,
  STORE_VERSION,
} from "@/lib/report/store";
import { type GuestMove, planGuest, withGuestClose } from "@/lib/session/guest-plan";
import {
  canPlayGuest,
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

function noChange() {
  return () => {};
}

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

const KIND_LABEL: Record<Shown["kind"], string> = {
  full: "Full report",
  partial: "Partial report",
};

/** A saved report, and whether its first session is still open to play. */
type Saved = { report: SavedReport; canPlay: boolean };

async function loadSaved(provider: Provider, name: string): Promise<Saved | undefined> {
  const [report, guest] = await Promise.all([loadReport(name, provider), loadGuest()]);
  return report && { report, canPlay: canPlayGuest(guest, name, provider) };
}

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
 * Words for the screen reader status region. Phase words only: the visible status line
 * changes on every analyzed move, so a live copy of it would talk nonstop.
 * Empty before a run and on an error, which has its own alert.
 * @param state - The report state, or null before a run.
 * @param site - The site name.
 */
function announceText(state: ReportState | null, site: string): string {
  switch (state?.kind) {
    case "fetching":
      return `Fetching games from ${site}`;
    case "analyzing":
      return "Analyzing your games";
    case "done":
    case "cancelled":
      return statusText(state, site);
    default:
      return "";
  }
}

/**
 * The report flow in the v1 design: site choice, username form, progress, cancel, error
 * states, and the partial or full report as cards. Reports are saved in IndexedDB.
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
  // False in the server HTML. A click before hydration would send a native form submit
  // and lose the run, so Analyze stays disabled until React hydrates.
  const hydrated = useSyncExternalStore(
    noChange,
    () => true,
    () => false,
  );
  const [site, setSite] = useState<Provider>(initialSite);
  const [username, setUsername] = useState(initialUser);
  const [state, setState] = useState<ReportState | null>(null);
  const [shown, setShown] = useState<Shown | null>(null);
  const [partialAt, setPartialAt] = useState<string | null>(null);
  const [saveNote, setSaveNote] = useState<string | null>(null);
  const [guestReady, setGuestReady] = useState(false);
  const abortRef = useRef<AbortController | null>(null);
  const analyzeRef = useRef<HTMLButtonElement>(null);
  // True when Cancel had focus at the click. Cancel unmounts when the run ends, so focus
  // then moves to Analyze instead of the page body.
  const cancelFocusRef = useRef(false);
  // Saves run one after another, so a slow partial save never replaces the full report.
  const savingRef = useRef<Promise<void>>(Promise.resolve());

  // Counts the Analyze clicks. Work that ends after a newer click must not change the screen.
  const runRef = useRef(0);

  useEffect(() => {
    let live = true;
    const run = runRef.current;
    if (initialUser) {
      void loadSaved(initialSite, initialUser).then((saved) => {
        if (!live || run !== runRef.current || !saved) return;
        showSaved(saved);
      });
    }
    return () => {
      live = false;
      abortRef.current?.abort();
    };
  }, [initialSite, initialUser]);

  function showSaved({ report, canPlay }: Saved) {
    setShown({ kind: report.kind, report: report.report });
    setSaveNote("Saved on this device");
    setGuestReady(canPlay);
  }

  function save(
    provider: Provider,
    name: string,
    kind: Shown["kind"],
    report: Report,
    run: number,
  ) {
    savingRef.current = savingRef.current.then(async () => {
      const saved = await saveReport({
        version: STORE_VERSION,
        provider,
        username: name,
        kind,
        savedAt: new Date().toISOString(),
        report,
      });
      if (run === runRef.current)
        setSaveNote(saved ? "Saved on this device" : "Not saved on this device");
    });
  }

  // Plans the first session from the full report. A started session is kept, as on the server.
  function saveSession(provider: Provider, name: string, moves: GuestMove[], run: number) {
    savingRef.current = savingRef.current.then(async () => {
      let record = await loadGuest();
      if (shouldRebuild(record, name, provider)) {
        const items = withGuestClose(planGuest(moves, 10));
        const next = newGuestRecord(name, items, newClientId(), new Date(), provider);
        record = (await saveGuest(next)) ? next : undefined;
      }
      if (run === runRef.current) setGuestReady(canPlayGuest(record, name, provider));
    });
  }

  async function onAnalyze(event: FormEvent) {
    event.preventDefault();
    const name = username.trim();
    if (!name) return;
    const provider = site;
    const run = ++runRef.current;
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
      const saved = await loadSaved(provider, name);
      if (run !== runRef.current) return;
      if (saved?.report.kind === "full") {
        setState(null);
        showSaved(saved);
        return;
      }
    }
    const controller = new AbortController();
    abortRef.current = controller;
    let partialShown = false;
    // Repeat positions reuse cached engine lines (G11). Without IndexedDB every move is searched.
    const cache = await openEngineCache();
    // Analyze stays enabled until the first update, so a second click can come first.
    if (run !== runRef.current) return;
    const final = await runReport(name, {
      fetchGames: SITES[provider].fetchGames,
      createEngine: async () => {
        const engine = await startEngine(ENGINE_URL);
        return cache ? cachedEngine(engine, cache) : engine;
      },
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
        save(provider, name, "partial", next.partial, run);
      },
    });
    abortRef.current = null;
    if (final.kind === "done") {
      setShown({ kind: "full", report: final.report });
      setPartialAt(null);
      save(provider, name, "full", final.report, run);
      saveSession(provider, name, final.guestMoves, run);
    }
  }

  const running = state?.kind === "fetching" || state?.kind === "analyzing";

  useEffect(() => {
    if (running || !cancelFocusRef.current) return;
    cancelFocusRef.current = false;
    analyzeRef.current?.focus();
  }, [running]);

  return (
    <main className="mx-auto flex min-h-screen max-w-[480px] flex-col gap-4 px-6 pt-6 pb-12">
      <Link href="/" className="font-display self-start text-lg">
        Premove
      </Link>
      <h1 className="font-display text-[32px] leading-tight tracking-[-0.02em]">Your report</h1>
      <form className="flex flex-col gap-3" onSubmit={onAnalyze}>
        <fieldset className="flex gap-2" disabled={running}>
          <legend className="sr-only">Site</legend>
          {(["lichess", "chesscom"] as const).map((value) => (
            // The native radio stays, clear and over the whole pill, so clicks, tests and
            // arrow keys reach it.
            <label key={value} className="pill relative">
              <input
                type="radio"
                name="site"
                value={value}
                className="absolute inset-0 cursor-pointer appearance-none opacity-0"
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
        <label htmlFor="username" className="text-muted-foreground mt-2 text-[13px]">
          {SITES[site].name} username
        </label>
        <input
          id="username"
          className="field w-full"
          required
          autoComplete="off"
          autoCapitalize="none"
          spellCheck={false}
          value={username}
          onChange={(event) => setUsername(event.target.value)}
        />
        {/* One primary per screen: the session link takes it once the report is ready. */}
        <button
          ref={analyzeRef}
          type="submit"
          className={guestReady ? "btn-secondary w-full" : "btn-primary w-full"}
          disabled={running || !hydrated}
        >
          Analyze
        </button>
        {running && (
          <button
            type="button"
            className="btn-secondary w-full"
            onClick={(event) => {
              cancelFocusRef.current = document.activeElement === event.currentTarget;
              abortRef.current?.abort();
            }}
          >
            Cancel
          </button>
        )}
      </form>
      {site === "chesscom" && <p className="text-muted-foreground text-[13px]">{NOT_AFFILIATED}</p>}
      <p data-testid="report-status" className="text-muted-foreground text-sm tabular-nums">
        {statusText(state, SITES[site].name)}
      </p>
      <p role="status" className="sr-only">
        {announceText(state, SITES[site].name)}
      </p>
      {state?.kind === "error" && (
        <p role="alert" data-testid="report-error" className="notice-error">
          {errorText(state.error, SITES[site].name)}
        </p>
      )}
      {partialAt && (
        <p data-testid="report-partial-at" className="text-muted-foreground text-[13px]">
          {partialAt}
        </p>
      )}
      {saveNote && (
        <p data-testid="report-saved" className="text-muted-foreground text-[13px]">
          {saveNote}
        </p>
      )}
      {guestReady && (
        <Link className="btn-primary w-full" href="/session">
          Play your first session
        </Link>
      )}
      {shown && (
        <>
          <p
            data-testid="report-kind"
            data-kind={shown.kind}
            className="text-muted-foreground self-start rounded-sm px-2 py-0.5 text-xs shadow-[inset_0_0_0_1px_var(--pm-line)]"
          >
            {KIND_LABEL[shown.kind]}
          </p>
          <ReportCards report={shown.report} />
        </>
      )}
    </main>
  );
}
