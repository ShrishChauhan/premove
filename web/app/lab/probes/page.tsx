import { notFound } from "next/navigation";

import { LabProbesClient } from "@/app/lab/probes/lab-probes-client";

/**
 * Probe lab page: runs the coach probes (G2c) on three fixture positions and times them.
 *
 * It is a developer tool, not a product page. A production build returns 404, so
 * `/lab/probes` never ships.
 */
export default function LabProbesPage() {
  if (process.env.NODE_ENV === "production") notFound();
  return <LabProbesClient />;
}
