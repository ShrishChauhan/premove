import type { components } from "@premove/api-client";

type TodayItem = components["schemas"]["TodayItem"];
type NameQuiz = components["schemas"]["NameQuiz"];

/** One chip of the naming quiz: a card key and its library title. */
export type NameChip = { key: string; title: string };

/** The naming quiz after a correct answer (design row D21), with its chips in display order. */
export type NameStep = { quiz: NameQuiz; chips: NameChip[] };

/**
 * The coach line after a pick. The API wrote the facts, from the detector rule.
 *
 * @param quiz - The item's quiz.
 * @param picked - The chip the user picked.
 * @param titles - Card titles by key.
 * @returns "Right: Fork. ..." or "It was Fork. ...".
 */
export function nameLine(
  quiz: NameQuiz,
  picked: string,
  titles: ReadonlyMap<string, string>,
): string {
  const title = titles.get(quiz.answer) ?? quiz.answer;
  const lead = picked === quiz.answer ? `Right: ${title}.` : `It was ${title}.`;
  return `${lead} ${quiz.tell}`;
}

/**
 * Picks the naming step after a played item. Only a correct answer asks.
 *
 * @param item - The played item, with the quiz the API set in the name arm.
 * @param correct - The attempt counts as correct: no wrong move, no hint, no skip.
 * @param titles - Card titles by key, or null when the library did not load.
 * @returns The step, or undefined without a quiz or a title for every chip.
 */
export function nameStep(
  item: Partial<Pick<TodayItem, "name_quiz">>,
  correct: boolean,
  titles: ReadonlyMap<string, string> | null,
): NameStep | undefined {
  const quiz = item.name_quiz;
  if (!correct || !quiz || !titles) return undefined;
  const chips = quiz.choices.map((key) => ({ key, title: titles.get(key) ?? "" }));
  if (chips.some((chip) => !chip.title)) return undefined;
  return { quiz, chips };
}
