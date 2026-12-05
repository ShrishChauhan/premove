"use client";

import { type FormEvent, useState, useSyncExternalStore } from "react";

import {
  initialValues,
  type SaveResult,
  saveTrainingSettings,
  type TrainingSettings,
  timezoneOptions,
} from "@/lib/setup/training-settings";

const MESSAGES: Record<SaveResult, string> = {
  saved: "Saved",
  invalid: "Check the values and try again",
  "signed-out": "Sign in again",
  error: "Saving failed. Try again",
};

const NO_ZONES: readonly string[] = [];
let zones: readonly string[] | null = null;

function noChange() {
  return () => {};
}

// The browser's values never change while the page is open. The server has none,
// so server and client HTML match and the browser values appear after hydration.
function browserZones(): readonly string[] {
  zones ??= Intl.supportedValuesOf("timeZone");
  return zones;
}

function browserZone(): string | undefined {
  return Intl.DateTimeFormat().resolvedOptions().timeZone;
}

/**
 * The setup form in one v1 card: cue time, session length, days per week, timezone.
 *
 * @param props - The component props.
 * @param props.saved - The saved settings, or null before the first save.
 */
export function SetupForm({ saved }: { saved: TrainingSettings | null }) {
  const supported = useSyncExternalStore(noChange, browserZones, () => NO_ZONES);
  const detected = useSyncExternalStore(noChange, browserZone, () => undefined);
  // False in the server HTML. Until React hydrates, a click would send a native form
  // submit that puts the values in the URL, so Save stays disabled until then.
  const hydrated = useSyncExternalStore(
    noChange,
    () => true,
    () => false,
  );
  // Edits only. Fields the user has not touched show the saved or default value.
  const [edits, setEdits] = useState<Partial<TrainingSettings>>({});
  const [result, setResult] = useState<SaveResult | null>(null);
  const [saving, setSaving] = useState(false);

  const values = { ...initialValues(saved, detected), ...edits };
  const targets = [...new Set([3, 4, 5, values.weekly_target])].sort((a, b) => a - b);

  function edit(change: Partial<TrainingSettings>) {
    setEdits((current) => ({ ...current, ...change }));
    setResult(null);
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setResult(await saveTrainingSettings(values));
    setSaving(false);
  }

  const failed = result !== null && result !== "saved";

  return (
    <form className="card flex flex-col gap-5" onSubmit={submit}>
      <label className="eyebrow flex flex-col gap-2">
        Reminder time
        {/* The default step gives "HH:MM". The API refuses seconds. */}
        <input
          className="field"
          required
          type="time"
          value={values.cue_time}
          onChange={(event) => edit({ cue_time: event.target.value })}
        />
      </label>
      <fieldset className="flex flex-wrap gap-2">
        <legend className="eyebrow mb-2">Session length</legend>
        {([5, 10] as const).map((minutes) => (
          // The native radio stays, clear and over the whole pill, so clicks, tests and arrow
          // keys reach it.
          <label className="pill relative" key={minutes}>
            <input
              checked={values.session_minutes === minutes}
              className="absolute inset-0 cursor-pointer appearance-none opacity-0"
              name="session_minutes"
              type="radio"
              onChange={() => edit({ session_minutes: minutes })}
            />
            {minutes} minutes
          </label>
        ))}
      </fieldset>
      <fieldset className="flex flex-wrap gap-2">
        <legend className="eyebrow mb-2">Days per week</legend>
        {targets.map((days) => (
          <label className="pill relative" key={days}>
            <input
              checked={values.weekly_target === days}
              className="absolute inset-0 cursor-pointer appearance-none opacity-0"
              name="weekly_target"
              type="radio"
              onChange={() => edit({ weekly_target: days })}
            />
            {days} days
          </label>
        ))}
      </fieldset>
      <label className="eyebrow flex flex-col gap-2">
        Timezone
        <select
          className="field"
          value={values.timezone}
          onChange={(event) => edit({ timezone: event.target.value })}
        >
          {timezoneOptions(supported, values.timezone).map((zone) => (
            <option key={zone} value={zone}>
              {zone}
            </option>
          ))}
        </select>
      </label>
      <button className="btn-primary w-full" disabled={saving || !hydrated} type="submit">
        Save
      </button>
      <p
        aria-live="polite"
        className={failed && !saving ? "error-text text-sm font-semibold" : "label-muted"}
        data-testid="setup-status"
      >
        {saving ? "Saving…" : result && MESSAGES[result]}
      </p>
    </form>
  );
}
