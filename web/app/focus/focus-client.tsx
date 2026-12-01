"use client";

import Link from "next/link";
import { useEffect, useReducer } from "react";

import { Home, SIGN_IN } from "@/app/session/session-run";
import { type CheckInAnswer, type Focus, formatDay, getCheckIn, saveFocus } from "@/lib/focus/api";
import { checkIn, INITIAL, otherChoices, start, type Turn } from "@/lib/focus/check-in";

type TurnProps = {
  name: Turn;
  answer: CheckInAnswer;
  failed: boolean;
  saving: boolean;
  onPick: (kind: Focus) => void;
  onOther: () => void;
};

// One check-in turn. Every sentence comes from the server. The web adds button labels only.
function TurnView({ name, answer, failed, saving, onPick, onOther }: TurnProps) {
  const top = answer.proposals[0];
  return (
    <section data-testid={`focus-${name}`} aria-labelledby="focus-heading">
      <h1 id="focus-heading">Weekly check-in</h1>
      {(name === "propose" ? answer.propose_text : answer.ask_text).map((line) => (
        <p key={line}>{line}</p>
      ))}
      {name === "propose" && top ? (
        <>
          <button type="button" disabled={saving} onClick={() => onPick(top.kind)}>
            Yes
          </button>
          <button type="button" disabled={saving} onClick={onOther}>
            Other options
          </button>
        </>
      ) : (
        <>
          {answer.proposals.map((proposal) => (
            <div key={proposal.kind}>
              <button type="button" disabled={saving} onClick={() => onPick(proposal.kind)}>
                {proposal.label}
              </button>
              <p>{proposal.evidence}</p>
            </div>
          ))}
          {otherChoices(answer).map((choice) => (
            <div key={choice.kind}>
              <button type="button" disabled={saving} onClick={() => onPick(choice.kind)}>
                {choice.label}
              </button>
            </div>
          ))}
        </>
      )}
      {failed && <p data-testid="focus-save-error">Could not save your focus. Try again.</p>}
    </section>
  );
}

/**
 * The weekly check-in: loads the turns, shows the propose or ask turn, saves the picked focus,
 * then shows the server's confirm line. A double tap sends one save.
 */
export function FocusClient() {
  const [state, dispatch] = useReducer(checkIn, INITIAL);
  const loading = state.name === "loading";

  useEffect(() => {
    if (!loading) return;
    let live = true;
    getCheckIn().then((result) => live && dispatch({ type: "loaded", result }));
    return () => {
      live = false;
    };
  }, [loading]);

  function pick(kind: Focus) {
    if (!start(state, kind)) return;
    dispatch({ type: "pick", kind });
    saveFocus(kind).then((result) => dispatch({ type: "saved", result }));
  }

  switch (state.name) {
    case "loading":
      return <p data-testid="focus-loading">Loading your check-in</p>;
    case "signed-out":
      return (
        <div data-testid="focus-signed-out">
          <p>Sign in to set your focus.</p>
          <a className="underline" href={SIGN_IN}>
            Sign in with Lichess
          </a>
        </div>
      );
    case "setup":
      return (
        <div data-testid="focus-setup">
          <p>Finish setup first.</p>
          <Link className="underline" href="/setup">
            Training settings
          </Link>
        </div>
      );
    case "error":
      return (
        <div data-testid="focus-error">
          <p>Could not load your check-in.</p>
          <button type="button" onClick={() => dispatch({ type: "retry" })}>
            Try again
          </button>
        </div>
      );
    case "confirmed":
      return (
        <div data-testid="focus-confirmed" className="flex flex-col gap-2">
          <p>{state.saved.confirm}</p>
          <Link className="underline" href="/session">
            Today&apos;s session
          </Link>
          <Home />
        </div>
      );
  }

  const saving = state.name === "saving";
  const { active } = state.answer;
  return (
    <>
      {active && (
        <p data-testid="focus-active">
          Current focus: {active.label}, until {formatDay(active.ends_on)}
        </p>
      )}
      <TurnView
        name={saving ? state.from : state.name}
        answer={state.answer}
        failed={!saving && state.failed}
        saving={saving}
        onPick={pick}
        onOther={() => dispatch({ type: "other" })}
      />
      <Home />
    </>
  );
}
