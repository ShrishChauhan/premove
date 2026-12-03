import { cleanup, render } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { ClearDeviceData } from "@/app/clear-device-data";
import { deleteDeviceData } from "@/lib/report/store";

vi.mock("@/lib/report/store", () => ({ deleteDeviceData: vi.fn(() => Promise.resolve()) }));

afterEach(cleanup);

test("deletes the device data once after render", () => {
  const { container } = render(<ClearDeviceData />);
  expect(deleteDeviceData).toHaveBeenCalledTimes(1);
  expect(container.innerHTML).toBe("");
});
