import { type Card, CATEGORY_LABELS } from "@/lib/concepts/api";

/**
 * Picks the cards an item shows: library cards the player has not met, in item order.
 *
 * @param keys - The item's concept keys from today's answer.
 * @param library - Every library card by key.
 * @param known - Keys the player met before this item.
 * @returns The new cards. Keys missing from the library are dropped.
 */
export function newCards(keys: string[], library: Map<string, Card>, known: Set<string>): Card[] {
  return keys.flatMap((key) => {
    const found = library.get(key);
    return found && !known.has(key) ? [found] : [];
  });
}

/** Props of `ConceptCard`. */
export type ConceptCardProps = {
  /** The new cards of one item. At least one. */
  cards: Card[];
  /** Called once the player taps Continue. */
  onContinue: () => void;
};

/**
 * The "concept met" card after an item. It shows only concepts new to the player. No animation.
 *
 * @param props - The component props.
 * @param props.cards - The new cards of one item.
 * @param props.onContinue - Called once the player taps Continue.
 */
export function ConceptCard({ cards, onContinue }: ConceptCardProps) {
  return (
    <section aria-label="Concept met" className="flex flex-1 flex-col gap-3">
      {cards.map((card) => (
        <article key={card.key} className="card flex flex-col gap-2">
          <p className="eyebrow">New card</p>
          <h2 className="font-display text-2xl leading-tight">{card.title}</h2>
          <p className="label-muted">{CATEGORY_LABELS[card.category]}</p>
          <p>{card.summary}</p>
        </article>
      ))}
      <button type="button" className="btn-primary mt-auto w-full" onClick={onContinue}>
        Continue
      </button>
    </section>
  );
}

/**
 * The end screen line that names the concepts met in this session, once each.
 *
 * @param props - The component props.
 * @param props.cards - The cards met, without repeats.
 */
export function ConceptsMet({ cards }: { cards: Card[] }) {
  if (cards.length === 0) return null;
  return (
    <p data-testid="concepts-met">Concepts met: {cards.map((card) => card.title).join(", ")}</p>
  );
}
