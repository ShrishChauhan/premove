import { render } from "@testing-library/react";
import { expect, test } from "vitest";

import { Horizon, ROUTE } from "@/app/horizon";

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
