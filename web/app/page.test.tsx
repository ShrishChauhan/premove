import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";

import Page from "@/app/page";

test("home page shows the app name as its heading", () => {
  render(<Page />);
  expect(screen.getByRole("heading", { level: 1, name: "Premove" })).toBeDefined();
});
