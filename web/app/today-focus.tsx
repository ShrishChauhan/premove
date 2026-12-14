"use client";

import { type ReactNode, useEffect, useState } from "react";

import type { Focus } from "@/lib/focus/api";
import { getTodayFocus, pickTodayFocus, type TodayFocus as Offer } from "@/lib/focus/today";

function CoachMark() {
  return <span className="text-muted-foreground text-xs font-semibold">Coach&apos;s pick</span>;
}

/**
 * The "Today's focus" card on the signed-in home (design row D13). The coach's pick comes with
 * a reason from the user's games. The choice arm shows both themes as buttons, and a tap
 * sets the theme of today's session. The assigned arm shows the pick only. Neither arm
 * gives a reward. No offer, a failed call and loading show nothing. The card has no motion.
 */
export function TodayFocus() {
  const [offer, setOffer] = useState<Offer | null>(null);
  const [saving, setSaving] = useState(false);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let live = true;
    getTodayFocus().then((next) => live && setOffer(next));
    return () => {
      live = false;
    };
  }, []);

  if (!offer) return null;

  async function pick(kind: Focus) {
    setSaving(true);
    const saved = await pickTodayFocus(kind);
    setSaving(false);
    setFailed(saved === null);
    if (saved) setOffer(saved);
  }

  const current = offer;
  // One button per theme. `aria-pressed` marks the theme that steers today's session.
  function themeButton(theme: Offer["pick"], mark: ReactNode) {
    return (
      <button
        type="button"
        className="btn-secondary w-full justify-between gap-3 aria-pressed:border-[var(--pm-accent-from)]"
        aria-pressed={current.chosen === theme.kind}
        disabled={saving}
        onClick={() => pick(theme.kind)}
      >
        {theme.label}
        {mark}
      </button>
    );
  }

  const reason = (
    <p data-testid="today-focus-reason" className="text-sm leading-[1.45] text-pretty">
      {offer.reason}
    </p>
  );
  return (
    <section data-testid="today-focus" className="bg-card flex flex-col gap-3 rounded-[18px] p-5">
      <h2 className="text-[15px] font-semibold">Today&apos;s focus</h2>
      {offer.arm === "assigned" ? (
        <>
          <p className="flex items-baseline gap-3 font-semibold">
            {offer.pick.label}
            <CoachMark />
          </p>
          {reason}
        </>
      ) : (
        <>
          <p className="text-muted-foreground text-sm">Pick one for today&apos;s session.</p>
          {themeButton(offer.pick, <CoachMark />)}
          {reason}
          {themeButton(offer.other, null)}
          {failed && (
            <p data-testid="today-focus-error" role="status" className="text-sm">
              Could not save your pick. Try again.
            </p>
          )}
        </>
      )}
    </section>
  );
}
