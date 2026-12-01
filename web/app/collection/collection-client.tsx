"use client";

import { useEffect, useState } from "react";

import { Home, SIGN_IN } from "@/app/session/session-run";
import {
  type Card,
  CATEGORY_LABELS,
  type CollectionResult,
  getCollection,
} from "@/lib/concepts/api";

// One library card. A locked card still shows its text, marked Locked.
function CardEntry({ card }: { card: Card }) {
  const id = `card-${card.key}`;
  return (
    <article aria-labelledby={id}>
      <h3 id={id}>{card.title}</h3>
      {!card.unlocked && <p>Locked</p>}
      <p>{card.summary}</p>
      {card.example_san && <p>{card.example_san.join(" ")}</p>}
    </article>
  );
}

/**
 * Loads the player's collection and lists it: per category its name and unlocked over
 * available, then its cards. A category with no cards says "No cards yet".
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
        <a className="underline" href={SIGN_IN}>
          Sign in with Lichess
        </a>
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

  const { categories, cards } = result.collection;
  return (
    <>
      <h1>Collection</h1>
      {categories.map(({ category, unlocked, available }) => {
        const id = `category-${category}`;
        const inCategory = cards.filter((card) => card.category === category);
        return (
          <section key={category} aria-labelledby={id}>
            <h2 id={id}>{CATEGORY_LABELS[category]}</h2>
            <p>
              {unlocked} / {available}
            </p>
            {inCategory.length === 0 && <p>No cards yet</p>}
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
