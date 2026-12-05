"use client";

import { type FormEvent, useId, useState } from "react";

import { playerExists } from "@/lib/chesscom/games";
import { NOT_AFFILIATED } from "@/lib/chesscom/copy";
import { CHESSCOM_NAME, type LinkedAccount, linkChesscom } from "@/lib/auth/linked";

const MESSAGES = {
  format: "Enter a Chess.com username: 3 to 25 letters, digits, _ or -.",
  "not-found": "Chess.com has no player with that username.",
  "chesscom-down": "Chess.com did not answer. Try again later.",
  conflict: "Linking a second site comes later.",
  "signed-out": "Sign in again to link a username.",
  error: "Premove could not link the username. Try again.",
} as const;

type Message = keyof typeof MESSAGES;

/**
 * The linked site accounts. A Lichess user sees their Lichess name. Anyone else sees their
 * Chess.com name, if any, and a form to link or change it. The browser checks the name on
 * Chess.com first. The server makes no Chess.com call.
 *
 * @param props - The component props.
 * @param props.accounts - The user's linked accounts, from `GET /linked-accounts`.
 */
export function LinkedAccounts({ accounts }: { accounts: LinkedAccount[] }) {
  const lichess = accounts.find((account) => account.provider === "lichess");
  const [linked, setLinked] = useState(
    accounts.find((account) => account.provider === "chesscom")?.username,
  );
  const [name, setName] = useState("");
  const [confirming, setConfirming] = useState<string | null>(null);
  const [message, setMessage] = useState<Message | null>(null);
  const [busy, setBusy] = useState(false);
  const inputId = useId();

  if (lichess) {
    return (
      <section className="flex flex-col items-start gap-1">
        <h2 className="text-xl font-semibold">Linked accounts</h2>
        <p>Lichess: {lichess.username}</p>
      </section>
    );
  }

  async function link(username: string) {
    setBusy(true);
    setMessage(null);
    try {
      const found = await playerExists(username);
      if (found !== "found") {
        setMessage(found === "not-found" ? "not-found" : "chesscom-down");
        return;
      }
      const result = await linkChesscom(username);
      if (typeof result === "string") {
        setMessage(result === "invalid" ? "format" : result);
        return;
      }
      setLinked(result.account.username);
      setName("");
    } catch {
      setMessage("chesscom-down");
    } finally {
      setBusy(false);
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    const username = name.trim();
    if (!CHESSCOM_NAME.test(username)) {
      setMessage("format");
      return;
    }
    if (linked && linked.toLowerCase() !== username.toLowerCase()) {
      // A new name removes the old name's games. Ask first.
      setMessage(null);
      setConfirming(username);
      return;
    }
    void link(username);
  }

  return (
    <section className="flex flex-col items-start gap-1">
      <h2 className="text-xl font-semibold">Linked accounts</h2>
      {linked ? (
        <p data-testid="chesscom-linked">Chess.com: {linked}</p>
      ) : (
        <p className="text-muted-foreground">
          Link your Chess.com username. Premove imports your public games from your browser.
        </p>
      )}
      {confirming ? (
        <div className="flex flex-col items-start gap-1">
          <p>Games from {linked} will be removed.</p>
          <div className="flex gap-3">
            <button
              className="underline"
              type="button"
              disabled={busy}
              onClick={() => {
                const username = confirming;
                setConfirming(null);
                void link(username);
              }}
            >
              Link {confirming}
            </button>
            <button className="underline" type="button" onClick={() => setConfirming(null)}>
              Keep {linked}
            </button>
          </div>
        </div>
      ) : (
        <form onSubmit={submit} className="flex flex-col items-start gap-1">
          <label htmlFor={inputId}>Chess.com username</label>
          <input
            id={inputId}
            className="rounded border px-2 py-1"
            value={name}
            autoComplete="off"
            onChange={(event) => setName(event.target.value)}
          />
          <button className="underline disabled:opacity-50" type="submit" disabled={busy}>
            {linked ? "Change username" : "Link username"}
          </button>
        </form>
      )}
      {message && (
        <p role="status" data-testid="link-message">
          {MESSAGES[message]}
        </p>
      )}
      <p className="text-muted-foreground text-sm">{NOT_AFFILIATED}</p>
    </section>
  );
}
