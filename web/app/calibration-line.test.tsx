import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { CalibrationLine } from "@/app/calibration-line";
import { getCalibration } from "@/lib/session/calibration";

vi.mock("@/lib/session/calibration", async (actual) => ({
  ...(await actual<typeof import("@/lib/session/calibration")>()),
  getCalibration: vi.fn(),
}));

afterEach(cleanup);
beforeEach(() => vi.resetAllMocks());

test("the line shows after 20 answers", async () => {
  vi.mocked(getCalibration).mockResolvedValue({ answers: 20, sure: 10, sure_right: 8 });
  render(<CalibrationLine />);
  const line = await screen.findByTestId("calibration-line");
  expect(line.textContent).toBe("When you were sure, you were right 8 of 10 times.");
});

test("nothing shows under 20 answers or on a failure", async () => {
  vi.mocked(getCalibration).mockResolvedValue({ answers: 19, sure: 10, sure_right: 8 });
  const { container } = render(<CalibrationLine />);
  await vi.waitFor(() => expect(getCalibration).toHaveBeenCalled());
  expect(container.textContent).toBe("");
  cleanup();

  vi.mocked(getCalibration).mockResolvedValue(null);
  const failed = render(<CalibrationLine />);
  await vi.waitFor(() => expect(getCalibration).toHaveBeenCalledTimes(2));
  expect(failed.container.textContent).toBe("");
});
