"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { receiptHeader } from "@/app/game-receipt";
import { Home } from "@/app/session/session-run";
import { SignIn } from "@/app/sign-in";
import {
  type Card,
  type CardStep,
  CATEGORY_LABELS,
  type CollectionResult,
  getCollection,
} from "@/lib/concepts/api";
import { ruleLabel } from "@/lib/concepts/rule";

const STEPS: { step: CardStep; label: string }[] = [
  { step: "met", label: "Met" },
  { step: "practised", label: "Practised" },
  { step: "seen", label: "Seen in your games" },
];

function times(n: number): string {
  return n === 1 ? "once" : `${n} times`;
}

/**
 * What the card proves, as its first line (design row D9). Null while it is locked.
 * @param card The card to describe.
 * @param lead The card leads Collection: Today's start met it in a game (design row D24).
 */
export function proofLine(card: Card, lead = false): string | null {
  if (card.step === "seen") {
    const games = card.moments.length === 1 ? "a rated game" : "rated games";
    return `Seen in your games: held ${times(card.moments.length)} in ${games}.`;
  }
  if (card.step === "practised") {
    return `Practised: solved ${times(card.solves)} on ${card.solve_days} days.`;
  }
  if (card.step === "met") return lead ? "Met in your games." : "Met in a session.";
  return null;
}

// One library card. A locked card still shows its text, marked Locked. A met card leads
// with its proof, then its ladder. Only a card seen in your games gets the accent edge.
// A met card links to its card session (design row D10). A saved rule shows as the
// player's own words, with its date (design row D17).
function CardEntry({ card, lead = false }: { card: Card; lead?: boolean }) {
  const id = `card-${card.key}`;
  const steps = card.game_step ? STEPS : STEPS.slice(0, 2);
  return (
    <article aria-labelledby={id} className={card.step === "seen" ? "card-seen" : undefined}>
      <h3 id={id}>{card.title}</h3>
      {!card.unlocked && <p>Locked</p>}
      {card.step && (
        <>
          <p>{proofLine(card, lead)}</p>
          <ol aria-label="Ladder">
            {steps.map(({ step, label }) => {
              const done = card.reached.includes(step);
              return (
                <li key={step} className={done ? undefined : "text-muted-foreground"}>
                  {label}
                  {done && <span className="sr-only">, done</span>}
                </li>
              );
            })}
          </ol>
        </>
      )}
      <p>{card.summary}</p>
      {card.rule && (
        <p data-testid="card-rule">
          {ruleLabel(card.rule.saved_at, new Date())}: <q>{card.rule.text}</q>
        </p>
      )}
      {card.example_san && <p>{card.example_san.join(" ")}</p>}
      {card.unlocked && (
        <Link className="link" href={`/train?card=${encodeURIComponent(card.key)}`}>
          Train this, 3 minutes
        </Link>
      )}
      {card.moments.length > 0 && (
        <>
          <h4>In your games</h4>
          <ul>
            {card.moments.map((found) => (
              <li key={`${found.played_at}-${found.text}`}>
                {receiptHeader(found)}. {found.text}
              </li>
            ))}
          </ul>
        </>
      )}
    </article>
  );
}

/**
 * Loads the player's collection and lists it: per category its name and unlocked over
 * available, then its cards. A category with no cards is hidden: the user cannot fill it yet.
 * Under 5 games, the card of Today's start moment comes first, under "From your games", and
 * leaves its category list (design row D24).
 */
export function CollectionClient() {
  const [result, setResult] = useState<CollectionResult | "loading">("loading");
  const [loadTry, setLoadTry] = useState(0);

  useEffect(() => {
    let live = true;
    getCollection().then((next) => live && setResult(next));
    return () => {
      live = false;
    };
  }, [loadTry]);

  if (result === "loading") return <p>Loading your collection</p>;
  if (result === "signed-out") {
    return (
      <>
        <p>Sign in to see your collection.</p>
        <SignIn />
      </>
    );
  }
  if (result === "error") {
    return (
      <>
        <p>Could not load your collection.</p>
        <button
          type="button"
          onClick={() => {
            setResult("loading");
            setLoadTry((n) => n + 1);
          }}
        >
          Try again
        </button>
      </>
    );
  }

  const { categories, cards, lead } = result.collection;
  const leadCard = cards.find((card) => card.key === lead && card.unlocked);
  return (
    <>
      <h1>Collection</h1>
      {leadCard && (
        <section aria-labelledby="lead-card">
          <h2 id="lead-card">From your games</h2>
          <CardEntry card={leadCard} lead />
        </section>
      )}
      {categories
        .filter(({ available }) => available > 0)
        .map(({ category, unlocked, available }) => {
          const id = `category-${category}`;
          const inCategory = cards.filter(
            (card) => card.category === category && card !== leadCard,
          );
          return (
            <section key={category} aria-labelledby={id}>
              <h2 id={id}>{CATEGORY_LABELS[category]}</h2>
              <p>
                {unlocked} / {available}
              </p>
              {inCategory.map((card) => (
                <CardEntry key={card.key} card={card} />
              ))}
            </section>
          );
        })}
      <Home />
    </>
  );
}
