import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";

import Page from "@/app/page";

test("home page shows the app name as its heading", () => {
  // A promise that never settles keeps the sign-in state in its loading fallback.
  render(<Page searchParams={new Promise(() => {})} />);
  expect(screen.getByRole("heading", { level: 1, name: "Premove" })).toBeDefined();
});
