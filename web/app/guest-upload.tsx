"use client";

import { useEffect, useState } from "react";

import { NOT_AFFILIATED } from "@/lib/chesscom/copy";
import { loadReport, type Provider, providerOf } from "@/lib/report/store";
import { loadGuest, saveGuest } from "@/lib/session/guest-store";
import { type UploadOutcome, uploadGuest } from "@/lib/session/guest-upload";

const SITE_NAMES: Record<Provider, string> = { lichess: "Lichess", chesscom: "Chess.com" };

// Part 4 lets a Google user link Lichess. Until then a Lichess guest signs in with Lichess.
const WAITING: Record<Provider, string> = {
  lichess: "Sign in with Lichess to keep your report.",
  chesscom: "Link your Chess.com username on the Account page to keep your report.",
};

function message(outcome: UploadOutcome, provider: Provider): string | null {
  switch (outcome) {
    case "done":
      return "Your first session is saved.";
    case "refused":
      return `This report is for another ${SITE_NAMES[provider]} player, so it stays on this device.`;
    case "waiting":
      return WAITING[provider];
    case "error":
      return "Your first session could not be saved. It will be tried on your next visit.";
    case "signed-out":
      return null;
  }
}

/**
 * Uploads the guest's report and first session once, after sign-in.
 *
 * Runs on each open of the home page. Only a pending record is sent. A `done` or `refused`
 * outcome is saved, so a later open sends nothing. Other outcomes retry on the next open.
 * `waiting` asks the user to link the report site first.
 */
export function GuestUpload() {
  const [shown, setShown] = useState<{ outcome: UploadOutcome; provider: Provider } | null>(null);

  useEffect(() => {
    let active = true;
    void (async () => {
      const record = await loadGuest();
      if (!record || record.upload !== "pending") return;
      const provider = providerOf(record);
      const saved = await loadReport(record.username, provider);
      if (!saved) return;
      const result = await uploadGuest(record, saved.report);
      if (result === "done" || result === "refused") {
        await saveGuest({ ...record, upload: result });
      }
      if (active) setShown({ outcome: result, provider });
    })();
    return () => {
      active = false;
    };
  }, []);

  const text = shown && message(shown.outcome, shown.provider);
  if (!text) return null;
  return (
    <div role="status" className="notice flex flex-col gap-1">
      <div className="flex gap-2">
        {shown.outcome === "done" && <span aria-hidden="true">✓</span>}
        <p
          data-testid="guest-upload-status"
          className={
            shown.outcome === "done"
              ? "font-semibold"
              : shown.outcome === "error"
                ? "error-text"
                : "text-muted-foreground"
          }
        >
          {text}
        </p>
      </div>
      {shown.provider === "chesscom" && (
        <p className="text-muted-foreground text-xs">{NOT_AFFILIATED}</p>
      )}
    </div>
  );
}
