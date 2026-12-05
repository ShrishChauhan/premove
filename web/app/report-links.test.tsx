import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";

import { ReportLinks } from "@/app/report-links";
import { NOT_AFFILIATED } from "@/lib/chesscom/copy";

test("links to the guest report for each site and shows the Chess.com line", () => {
  render(<ReportLinks />);

  expect(screen.getByRole("link", { name: "Lichess" }).getAttribute("href")).toBe(
    "/report?site=lichess",
  );
  expect(screen.getByRole("link", { name: "Chess.com" }).getAttribute("href")).toBe(
    "/report?site=chesscom",
  );
  expect(screen.getByText(NOT_AFFILIATED)).toBeTruthy();
});
