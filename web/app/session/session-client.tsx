"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { GuestSignIn, Home, SessionRun } from "@/app/session/session-run";
import { SignIn } from "@/app/sign-in";
import {
  completeSession,
  fetchToday,
  saveAttempt,
  startSession,
  type TodayResult,
  type TodaySession,
} from "@/lib/session/api";
import { browserImport } from "@/lib/import/run-import";
import { providerOf } from "@/lib/report/store";
import { guestCalls, type GuestRecord, loadGuest } from "@/lib/session/guest-store";

// Only a scheduled or started session with an id has items to play.
function playable(session: TodaySession): session is TodaySession & { session_id: string } {
  const open = session.status === "scheduled" || session.status === "started";
  return open && session.session_id !== null && session.items.length > 0;
}

/**
 * Loads today's session and plays it with `SessionRun`, or shows why there is none.
 *
 * A signed-out visitor plays the guest session from IndexedDB instead, if the report built one.
 * Its saves stay on the device. The engine starts only when a session has items. The API and
 * the guest record keep the first saved attempt per item.
 *
 * A signed-in open also imports new games once, with no engine. Its result changes
 * nothing on this page, and a failure stays quiet. The end screen analyzes them.
 */
export function SessionClient() {
  const [today, setToday] = useState<TodayResult | "loading">("loading");
  const [loadTry, setLoadTry] = useState(0);
  const [guest, setGuest] = useState<GuestRecord | undefined>(undefined);
  const importSignal = useRef<AbortSignal | undefined>(undefined);
  const imported = useRef(false);

  // Declared first, so the signal exists before any today answer arrives.
  useEffect(() => {
    const controller = new AbortController();
    importSignal.current = controller.signal;
    return () => controller.abort();
  }, []);

  useEffect(() => {
    let live = true;
    fetchToday().then(async (result) => {
      if (live && result !== "signed-out" && !imported.current) {
        imported.current = true;
        browserImport(importSignal.current).catch(() => undefined);
      }
      // A guest record is read only when signed out, so a signed-in user never plays it.
      const record = result === "signed-out" ? await loadGuest() : undefined;
      if (!live) return;
      setGuest(record);
      setToday(result);
    });
    return () => {
      live = false;
    };
  }, [loadTry]);

  if (today === "loading") return <p>Loading today&apos;s session</p>;
  if (today === "signed-out") {
    if (guest?.status === "completed") {
      return (
        <>
          <p>First session done</p>
          <GuestSignIn site={providerOf(guest)} />
        </>
      );
    }
    if (guest && guest.items.length > 0) {
      return (
        <SessionRun
          key={guest.clientId}
          items={guest.items}
          started={guest.status === "started"}
          calls={guestCalls()}
          signedIn={false}
          guestSite={providerOf(guest)}
        />
      );
    }
    return (
      <>
        <p>Sign in to train.</p>
        <SignIn />
        <Link className="underline" href="/report">
          Get your report
        </Link>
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
      empty: "No session today yet. Play a few rated games, then come back.",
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
  const session = typeof today === "object" && playable(today.session) ? today.session : null;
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

  const id = session.session_id;
  return (
    <SessionRun
      key={id}
      items={session.items}
      started={session.status === "started"}
      calls={{
        start: () => startSession(id),
        attempt: (body) => saveAttempt(id, body),
        complete: () => completeSession(id),
      }}
      signedIn
    />
  );
}
