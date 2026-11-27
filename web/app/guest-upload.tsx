"use client";

import { useEffect, useState } from "react";

import { loadReport } from "@/lib/report/store";
import { loadGuest, saveGuest } from "@/lib/session/guest-store";
import { type UploadOutcome, uploadGuest } from "@/lib/session/guest-upload";

function message(outcome: UploadOutcome): string | null {
  switch (outcome) {
    case "done":
      return "Your first session is saved.";
    case "refused":
      return "This report is for another Lichess player, so it stays on this device.";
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
 */
export function GuestUpload() {
  const [outcome, setOutcome] = useState<UploadOutcome | null>(null);

  useEffect(() => {
    let active = true;
    void (async () => {
      const record = await loadGuest();
      if (!record || record.upload !== "pending") return;
      const saved = await loadReport(record.username);
      if (!saved) return;
      const result = await uploadGuest(record, saved.report);
      if (result === "done" || result === "refused") {
        await saveGuest({ ...record, upload: result });
      }
      if (active) setOutcome(result);
    })();
    return () => {
      active = false;
    };
  }, []);

  const text = outcome && message(outcome);
  if (!text) return null;
  return <p data-testid="guest-upload-status">{text}</p>;
}
