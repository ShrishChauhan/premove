"use client";

import { useEffect, useState } from "react";

import { calibrationLine, getCalibration } from "@/lib/session/calibration";

/**
 * The How sure? calibration line on the signed-in home (design row D20). It shows after 20
 * answers with a confidence. Loading, errors and fewer answers show nothing.
 */
export function CalibrationLine() {
  const [line, setLine] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    getCalibration().then((c) => live && setLine(c ? calibrationLine(c) : null));
    return () => {
      live = false;
    };
  }, []);

  if (!line) return null;
  return (
    <p data-testid="calibration-line" className="text-muted-foreground text-sm">
      {line}
    </p>
  );
}
