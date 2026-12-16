import { describe, expect, it } from "vitest";

import { nameLine, nameStep } from "@/lib/concepts/naming";

const quiz = {
  answer: "fork",
  choices: ["pin", "fork", "skewer"],
  tell: "One of your pieces hit two targets at once, and you won one of them.",
};
const titles = new Map([
  ["fork", "Fork"],
  ["pin", "Pin"],
  ["skewer", "Skewer"],
]);

describe("nameLine", () => {
  it("leads with Right for the asked card", () => {
    expect(nameLine(quiz, "fork", titles)).toBe(`Right: Fork. ${quiz.tell}`);
  });

  it("names the asked card after a wrong pick", () => {
    expect(nameLine(quiz, "pin", titles)).toBe(`It was Fork. ${quiz.tell}`);
  });
});

describe("nameStep", () => {
  it("gives the quiz with chip titles after a correct answer", () => {
    expect(nameStep({ name_quiz: quiz }, true, titles)).toEqual({
      quiz,
      chips: [
        { key: "pin", title: "Pin" },
        { key: "fork", title: "Fork" },
        { key: "skewer", title: "Skewer" },
      ],
    });
  });

  it("gives nothing after a wrong answer or without a quiz", () => {
    expect(nameStep({ name_quiz: quiz }, false, titles)).toBeUndefined();
    expect(nameStep({ name_quiz: null }, true, titles)).toBeUndefined();
    expect(nameStep({}, true, titles)).toBeUndefined();
  });

  it("gives nothing when a chip has no title", () => {
    expect(nameStep({ name_quiz: quiz }, true, new Map([["fork", "Fork"]]))).toBeUndefined();
    expect(nameStep({ name_quiz: quiz }, true, null)).toBeUndefined();
  });
});
