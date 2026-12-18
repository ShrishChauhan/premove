"use client";

import type { components } from "@premove/api-client";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { AnalyzeOnOpen } from "@/app/analyze-on-open";
import { Horizon, litSquares } from "@/app/horizon";
import { ConceptCard, ConceptsMet, newCards } from "@/app/session/concept-card";
import { EndCard } from "@/app/session/end-card";
import { IdeaCard } from "@/app/session/idea-card";
import { ItemPlayer } from "@/app/session/item-player";
import { NameCard } from "@/app/session/name-card";
import { PushPrompt } from "@/app/session/push-prompt";
import { RulePrompt, RuleQuoteCard } from "@/app/session/rule-card";
import { WorkedCard } from "@/app/session/worked-card";
import { SignIn } from "@/app/sign-in";
import { NOT_AFFILIATED } from "@/lib/chesscom/copy";
import { type Card, getCollection } from "@/lib/concepts/api";
import { type NameStep, nameStep } from "@/lib/concepts/naming";
import { type RuleStep, ruleStep } from "@/lib/concepts/rule";
import { workedSteps } from "@/lib/concepts/worked";
import { ENGINE_URL, startEngine } from "@/lib/engine/worker-engine";
import { itemEngine, type ItemEngine } from "@/lib/session/engine";
import type { Provider } from "@/lib/report/store";
import { FOCUS_CUE, type ItemResult, RECEIPT_PROMISE } from "@/lib/session/focus";
import { createSync, type Sync, type SyncCalls, type SyncState } from "@/lib/session/sync";

type TodayItem = components["schemas"]["TodayItem"];
type LeftOff = components["schemas"]["LeftOff"];
type SlideIdea = components["schemas"]["SlideIdea"];
type EngineState =
  { status: "loading" } | { status: "ready"; engine: ItemEngine } | { status: "failed" };
type Stage = "intro" | "playing" | "end";

const SAVE_TEXT: Record<SyncState, string> = {
  saving: "Saving your results",
  saved: "Results saved",
  failed: "Could not save your results.",
  "signed-out": "Sign in to save your results.",
  refused: "The server did not accept these results.",
};

/**
 * The home link.
 *
 * @param props - The component props.
 * @param props.className - The link classes. A plain `.link` by default.
 */
export function Home({ className = "link" }: { className?: string }) {
  return (
    <Link className={className} href="/">
      Home
    </Link>
  );
}

/**
 * The v1 session progress bar: one segment per item. Done items are white, the current one
 * 42% and the rest 16%. Hidden from screen readers, since the text names the position.
 *
 * @param props - The component props.
 * @param props.total - The item count.
 * @param props.done - Items finished. The next one is current while playing.
 * @param props.playing - False on the intro, where no item is current.
 */
export function Segments({
  total,
  done,
  playing,
}: {
  total: number;
  done: number;
  playing: boolean;
}) {
  return (
    <div aria-hidden="true" data-testid="segments" className="flex gap-1">
      {Array.from({ length: total }, (_, i) => (
        <div
          key={i}
          className={`h-[3px] flex-1 rounded-[2px] ${
            i < done
              ? "bg-foreground"
              : i === done && playing
                ? "bg-foreground/42"
                : "bg-foreground/16"
          }`}
        />
      ))}
    </div>
  );
}

/** Props of `SessionRun`. */
export type SessionRunProps = {
  /** The items in play order. At least one. */
  items: TodayItem[];
  /** True when the session was started before. The button then says Continue. */
  started: boolean;
  /** Where start, each attempt and complete are saved. */
  calls: SyncCalls;
  /** False for a guest. Saves then stay on this device until sign-in. */
  signedIn: boolean;
  /** The guest report site. Lichess by default. */
  guestSite?: Provider;
  /** The signed-in session id. The end screen reads its end card (design row D18). */
  sessionId?: string;
  /** Set when the first item is the position the last end card showed. */
  leftOff?: LeftOff | null;
  /** The intro heading. Today's session and its item count by default. */
  heading?: string;
  /** Design row D20: the sure arm asks how sure each first try is. */
  howSure?: boolean;
};

/**
 * The sign-in form a guest sees after the session. A Chess.com guest signs in with Google,
 * then links the username.
 *
 * @param props - The component props.
 * @param props.site - The guest report site.
 */
export function GuestSignIn({ site = "lichess" }: { site?: Provider }) {
  return (
    <>
      {site === "chesscom" && (
        <>
          <p data-testid="guest-chesscom-sign-in">
            Chess.com players: sign in with Google, then link your username.
          </p>
          <p className="text-muted-foreground text-sm">{NOT_AFFILIATED}</p>
        </>
      )}
      <SignIn label="Sign in with Lichess to save this session" />
    </>
  );
}

/**
 * Plays one session: starts the engine, plays each item and shows the end screen.
 *
 * It owns the engine worker. It starts one on mount and quits it on unmount. Saves run in a
 * serial queue (`createSync`), so play never waits on a save. A started session replays from
 * item 1. The end screen quits the engine first. A signed-in end screen then analyzes the
 * pending games once, with the engine pool.
 *
 * A signed-in run reads the collection once. After a played item, it shows a card for each
 * concept new to the player. The end screen names the concepts met, once each. A guest or a
 * failed read shows no card. Before those cards, a played item may ask for the player's own
 * rule or quote one back (design row D17). Before the rule, a correct answer in the D21 name
 * arm asks which idea it was. The rule prompt shows the card title, so the name comes first.
 * In that arm the asked card is met only when named right. A played slide item shows its idea
 * before all of these (c12c).
 *
 * An item with a D23 worked example shows it first. A watched example saves a skip and moves
 * on, so it asks no name and no rule. "I know this one" plays the item as usual.
 *
 * @param props - The component props.
 * @param props.items - The items in play order.
 * @param props.started - True when the session was started before.
 * @param props.calls - Where start, each attempt and complete are saved.
 * @param props.signedIn - False for a guest.
 * @param props.guestSite - The guest report site.
 * @param props.sessionId - The signed-in session id, for the end card.
 * @param props.leftOff - The last end card's position, when it opens this session.
 * @param props.heading - The intro heading, for a card session (design row D10).
 * @param props.howSure - True in the D20 sure arm.
 */
export function SessionRun(props: SessionRunProps) {
  const { items, started, calls, signedIn, guestSite, sessionId, leftOff, heading, howSure } =
    props;
  const [engine, setEngine] = useState<EngineState>({ status: "loading" });
  const [engineTry, setEngineTry] = useState(0);
  const [stage, setStage] = useState<Stage>("intro");
  const [index, setIndex] = useState(0);
  const [results, setResults] = useState<ItemResult[]>([]);
  const [save, setSave] = useState<SyncState>("saved");
  const sync = useRef<Sync | null>(null);
  const stopEngine = useRef(() => {});
  const [library, setLibrary] = useState<Map<string, Card> | null>(null);
  // Keys the player knows: unlocked before this run, or shown as new in it.
  const known = useRef(new Set<string>());
  const [met, setMet] = useState<string[]>([]);
  const [shown, setShown] = useState<Card[]>([]);
  const [rule, setRule] = useState<RuleStep | undefined>();
  const [idea, setIdea] = useState<SlideIdea | undefined>();
  // Card keys asked for a rule in this run, so each card asks once.
  const asked = useRef(new Set<string>());
  const [naming, setNaming] = useState<{ step: NameStep; itemId: string } | undefined>();
  // The item whose worked example the player skipped with "I know this one" (D23).
  const [handed, setHanded] = useState<string | undefined>();

  useEffect(() => {
    if (!signedIn) return;
    let live = true;
    getCollection().then((result) => {
      if (!live || typeof result !== "object") return;
      const { cards } = result.collection;
      known.current = new Set(cards.filter((card) => card.unlocked).map((card) => card.key));
      setLibrary(new Map(cards.map((card) => [card.key, card])));
    });
    return () => {
      live = false;
    };
  }, [signedIn]);

  useEffect(() => {
    let live = true;
    let worker: { quit: () => void } | undefined;
    const stop = () => {
      worker?.quit();
      worker = undefined;
    };
    stopEngine.current = stop;
    startEngine(ENGINE_URL).then(
      (next) => {
        // A start that settles after unmount (or the dev double effect) quits at once.
        if (!live) return next.quit();
        worker = next;
        setEngine({ status: "ready", engine: itemEngine(next) });
      },
      () => live && setEngine({ status: "failed" }),
    );
    return () => {
      live = false;
      stop();
    };
  }, [engineTry]);

  // Plays the next item, or completes the session after the last one.
  function advance() {
    if (index + 1 < items.length) return setIndex(index + 1);
    sync.current?.complete();
    // Frees the worker before the end screen starts the analysis pool.
    stopEngine.current();
    setStage("end");
  }

  // Records the concepts of a played item and returns its new cards. A skip meets nothing.
  // `held` is the D21 asked card, met only when named right. Guest items carry no keys.
  function meet(all: string[], held?: string): Card[] {
    if (!library) return [];
    const keys = all.filter((key) => key !== held);
    const fresh = newCards(keys, library, known.current);
    for (const card of fresh) known.current.add(card.key);
    setMet((list) => [...new Set([...list, ...keys.filter((key) => library.has(key))])]);
    return fresh;
  }

  function begin() {
    sync.current = createSync(calls, { onChange: setSave });
    sync.current.start();
    setStage("playing");
  }

  if (stage === "end") {
    // Dropped items no longer work, so they count neither way. Skips count as unsolved.
    const counted = results.filter((result) => !result.dropped);
    const solved = counted.filter((result) => result.correct && !result.skipped).length;
    return (
      <>
        <Horizon lit={litSquares(solved, counted.length)} />
        <p className="eyebrow" data-testid="end-count">
          Session complete · {solved} of {counted.length} solved
        </p>
        <h1 className="font-display text-[44px] leading-none tracking-[-0.02em]">Session done</h1>
        <p className="label-muted">Each solve lights more of the route.</p>
        {/* After the save queue empties, so the completion and its end card are stored. */}
        {signedIn && sessionId && save === "saved" && <EndCard sessionId={sessionId} />}
        <div className="card flex flex-col gap-1">
          <p className="eyebrow">Next game</p>
          <p className="font-semibold" data-testid="next-game-focus">
            {FOCUS_CUE.when}
          </p>
          <p className="label-muted">{FOCUS_CUE.then}</p>
          {signedIn && (
            <p className="label-muted" data-testid="receipt-promise">
              {RECEIPT_PROMISE}
            </p>
          )}
        </div>
        {save === "failed" ? (
          <div className="notice-error flex flex-col items-start gap-3">
            <p data-testid="save-state">{SAVE_TEXT.failed}</p>
            <button
              type="button"
              className="btn-secondary w-full"
              onClick={() => sync.current?.retry()}
            >
              Retry
            </button>
          </div>
        ) : (
          <p className="label-muted" data-testid="save-state">
            {!signedIn && save === "saved" ? "Saved on this device" : SAVE_TEXT[save]}
          </p>
        )}
        <div className="label-muted flex flex-col gap-2">
          {library && <ConceptsMet cards={met.flatMap((key) => library.get(key) ?? [])} />}
          {save === "signed-out" && <SignIn />}
          {!signedIn && <GuestSignIn site={guestSite} />}
          {/* The import ran on open. Only the analysis runs here. */}
          {signedIn && <AnalyzeOnOpen importFirst={false} />}
        </div>
        <div className="mt-auto flex flex-col gap-3">
          <PushPrompt signedIn={signedIn} />
          {signedIn && (
            <Link className="link self-center" href="/collection">
              Collection
            </Link>
          )}
          <Home className="btn-primary w-full" />
        </div>
      </>
    );
  }

  const item = items[index];
  if (stage === "playing" && idea) {
    return (
      <IdeaCard
        idea={idea}
        onContinue={() => {
          setIdea(undefined);
          // The name, rule and concept-met cards wait behind the idea.
          if (!naming && !rule && shown.length === 0) advance();
        }}
      />
    );
  }
  if (stage === "playing" && naming) {
    const { step, itemId } = naming;
    return (
      <NameCard
        key={itemId}
        step={step}
        onDone={(picked) => {
          if (picked) sync.current?.name({ item_id: itemId, picked });
          const fresh = picked === step.quiz.answer ? meet([step.quiz.answer]) : [];
          setNaming(undefined);
          if (fresh.length > 0) setShown((list) => [...list, ...fresh]);
          if (!rule && shown.length === 0 && fresh.length === 0) advance();
        }}
      />
    );
  }
  if (stage === "playing" && rule) {
    // The concept-met cards wait behind the rule step.
    const next = () => {
      setRule(undefined);
      if (shown.length === 0) advance();
    };
    const key = rule.kind === "ask" ? rule.key : rule.quote.concept_key;
    const title = library?.get(key)?.title;
    return rule.kind === "ask" ? (
      <RulePrompt key={key} cardKey={key} title={title} onDone={next} />
    ) : (
      <RuleQuoteCard quote={rule.quote} title={title} onContinue={next} />
    );
  }
  if (stage === "playing" && shown.length > 0) {
    return (
      <ConceptCard
        cards={shown}
        onContinue={() => {
          setShown([]);
          advance();
        }}
      />
    );
  }
  const worked = item?.worked && item.item_id !== handed ? item.worked : undefined;
  const steps = item && worked ? workedSteps(item.epd, item.solution_uci, worked.idea) : [];
  if (stage === "playing" && item && steps.length > 1) {
    const { item_id: itemId, kind, role } = item;
    return (
      <>
        <Segments total={items.length} done={index} playing />
        <WorkedCard
          key={itemId}
          epd={item.epd}
          steps={steps}
          onDone={(end) => {
            if (end === "known") return setHanded(itemId);
            const body = { item_id: itemId, correct: false, hints_used: 0, time_ms: 0 };
            const counts = { refutations: 0, punishments_found: 0 };
            sync.current?.attempt({ ...body, ...counts, skipped: true, worked: "watched" });
            // The coach played it, so the end screen counts it neither way.
            setResults((list) => [
              ...list,
              { kind, role, correct: false, skipped: true, dropped: true },
            ]);
            advance();
          }}
        />
      </>
    );
  }
  if (stage === "playing" && engine.status === "ready" && item) {
    return (
      <>
        <Segments total={items.length} done={index} playing />
        <p className="label-muted text-center">
          Item {index + 1} of {items.length}
        </p>
        <ItemPlayer
          key={item.item_id}
          item={item}
          engine={engine.engine}
          howSure={howSure}
          onDone={(body, { dropped }) => {
            sync.current?.attempt(item.item_id === handed ? { ...body, worked: "known" } : body);
            const { kind, role } = item;
            const { correct, skipped } = body;
            setResults((list) => [...list, { kind, role, correct, skipped, dropped }]);
            // The D21 name arm holds back the asked card until a right name.
            const fresh = skipped ? [] : meet(item.concepts, item.name_quiz?.answer);
            const titles = library && new Map([...library].map(([key, c]) => [key, c.title]));
            const ask = skipped || dropped ? undefined : nameStep(item, correct, titles);
            const step = skipped || dropped ? undefined : ruleStep(item, correct, asked.current);
            if (step?.kind === "ask") asked.current.add(step.key);
            const told = skipped || dropped ? undefined : (item.slide_idea ?? undefined);
            setIdea(told);
            if (ask) setNaming({ step: ask, itemId: item.item_id });
            if (step) setRule(step);
            if (fresh.length > 0) setShown(fresh);
            if (!told && !ask && !step && fresh.length === 0) advance();
          }}
        />
      </>
    );
  }

  return (
    <>
      <Segments total={items.length} done={0} playing={false} />
      <h1 className="font-display mt-6 text-[32px] leading-tight tracking-[-0.01em]">
        {heading ?? `Today's session: ${items.length} ${items.length === 1 ? "item" : "items"}`}
      </h1>
      {leftOff && leftOff.item_id === items[0]?.item_id && (
        <div className="card mt-4 flex flex-col gap-1" data-testid="left-off">
          <p className="eyebrow">You left off here.</p>
          <p className="font-semibold">{leftOff.question}</p>
        </div>
      )}
      <div className="mt-auto flex flex-col gap-3">
        {engine.status === "failed" ? (
          <div className="notice-error flex flex-col items-start gap-3">
            <p>The engine did not load.</p>
            <button
              type="button"
              className="btn-secondary w-full"
              onClick={() => {
                setEngine({ status: "loading" });
                setEngineTry((n) => n + 1);
              }}
            >
              Try again
            </button>
          </div>
        ) : engine.status === "ready" ? (
          <button type="button" className="btn-primary w-full" onClick={begin}>
            {started ? "Continue" : "Start"}
          </button>
        ) : null}
        {/* Stays mounted, so screen readers hear the loading line. Hidden while empty. */}
        <p
          role="status"
          className={engine.status === "loading" ? "label-muted text-center" : "sr-only"}
        >
          {engine.status === "loading" ? "Loading the engine" : ""}
        </p>
      </div>
    </>
  );
}
