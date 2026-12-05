import { render } from "@testing-library/react";
import { expect, test } from "vitest";

import { Horizon, litSquares, ROUTE } from "@/app/horizon";

const FILES = "abcdefgh";

function coords(square: string): [number, number] {
  return [FILES.indexOf(square.charAt(0)), Number(square.charAt(1))];
}

test("the route is 8 distinct squares on the board", () => {
  expect(ROUTE).toHaveLength(8);
  expect(new Set(ROUTE).size).toBe(8);
  for (const square of ROUTE) expect(square).toMatch(/^[a-h][1-8]$/);
});

test("each route step is a knight move", () => {
  for (let i = 1; i < ROUTE.length; i++) {
    const [f1, r1] = coords(ROUTE[i - 1] ?? "");
    const [f2, r2] = coords(ROUTE[i] ?? "");
    const step = [Math.abs(f2 - f1), Math.abs(r2 - r1)].sort().join(",");
    expect(step, `${ROUTE[i - 1]} to ${ROUTE[i]}`).toBe("1,2");
  }
});

test("draws 64 squares, marks the 8 route squares, and hides from screen readers", () => {
  const { container } = render(<Horizon />);
  const root = container.firstElementChild;

  expect(root?.getAttribute("aria-hidden")).toBe("true");
  expect(container.querySelectorAll("[data-square]")).toHaveLength(64);
  const marked = [...container.querySelectorAll("[data-route]")].map((el) =>
    el.getAttribute("data-route"),
  );
  expect(marked).toEqual([...ROUTE]);
  expect(container.querySelectorAll("[data-step]")).toHaveLength(7);
});

test.each([
  [0, 0, 0],
  [0, 5, 0],
  [6, 8, 6],
  [1, 2, 4],
  [1, 3, 3],
  [2, 3, 5],
  [5, 5, 8],
  [1, 17, 1],
  [15, 16, 7],
])("litSquares(%i, %i) lights %i", (solved, total, lit) => {
  expect(litSquares(solved, total)).toBe(lit);
});

test("a partial route lights the first marks and the steps between them", () => {
  const { container } = render(<Horizon lit={3} />);
  const marks = [...container.querySelectorAll("[data-route]")];
  expect(marks.map((el) => el.hasAttribute("data-lit"))).toEqual([
    true,
    true,
    true,
    false,
    false,
    false,
    false,
    false,
  ]);
  const steps = [...container.querySelectorAll("[data-step]")];
  expect(steps.map((el) => el.hasAttribute("data-lit"))).toEqual([
    true,
    true,
    false,
    false,
    false,
    false,
    false,
  ]);
});

test("the default horizon lights the whole route", () => {
  const { container } = render(<Horizon />);
  expect(container.querySelectorAll("[data-route][data-lit]")).toHaveLength(8);
  expect(container.querySelectorAll("[data-step][data-lit]")).toHaveLength(7);
});

test("lit marks and steps trace in route order, each step between its two marks", () => {
  const { container } = render(<Horizon />);
  const order = (selector: string) =>
    [...container.querySelectorAll<HTMLElement>(selector)].map((el) => {
      expect(el.classList.contains("hz-trace")).toBe(true);
      return el.style.getPropertyValue("--hz-i");
    });
  expect(order("[data-route]")).toEqual(["0", "1", "2", "3", "4", "5", "6", "7"]);
  expect(order("[data-step]")).toEqual(["0.5", "1.5", "2.5", "3.5", "4.5", "5.5", "6.5"]);
});

test("unlit marks and steps do not trace", () => {
  const { container } = render(<Horizon lit={3} />);
  const unlit = [
    ...container.querySelectorAll<HTMLElement>(":is([data-route], [data-step]):not([data-lit])"),
  ];
  expect(unlit).toHaveLength(10);
  for (const el of unlit) {
    expect(el.classList.contains("hz-trace")).toBe(false);
    expect(el.style.getPropertyValue("--hz-i")).toBe("");
  }
});
