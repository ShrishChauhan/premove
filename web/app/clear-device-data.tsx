"use client";

import { useEffect } from "react";

import { deleteDeviceData } from "@/lib/report/store";

/**
 * Deletes the `premove` IndexedDB database on this device after an account deletion.
 * Renders nothing.
 */
export function ClearDeviceData() {
  useEffect(() => {
    void deleteDeviceData();
  }, []);
  return null;
}
