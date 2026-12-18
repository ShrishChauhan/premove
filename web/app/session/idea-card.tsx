import type { components } from "@premove/api-client";

type SlideIdea = components["schemas"]["SlideIdea"];

// Each idea passed a blind trust check (c12). The text is about the slide, not the item's move.
const TEXT: Record<SlideIdea, string> = {
  pair: "you gave up the bishop pair",
  development: "you fell behind in development",
};

/**
 * Names what went wrong over the slow slide that a played item comes from (c12c).
 *
 * @param props - The component props.
 * @param props.idea - The idea from the server.
 * @param props.onContinue - Called once the player taps Continue.
 */
export function IdeaCard({ idea, onContinue }: { idea: SlideIdea; onContinue: () => void }) {
  return (
    <section aria-label="From your game" className="flex flex-1 flex-col gap-3">
      <div className="card flex flex-col gap-2">
        <p className="eyebrow">From your game</p>
        <p className="font-display text-xl leading-tight" data-testid="slide-idea">
          Your position got worse over several moves here. One reason: {TEXT[idea]}.
        </p>
      </div>
      <button type="button" className="btn-primary mt-auto w-full" onClick={onContinue}>
        Continue
      </button>
    </section>
  );
}
