import { notFound } from "next/navigation";

import { LabClient } from "@/app/lab/lab-client";

/**
 * Engine lab page: imports a user's games and benchmarks engine builds.
 *
 * It is a C2 spike tool, not a product page. A production build returns 404, so `/lab`
 * never ships. Session C4 deletes or replaces it.
 */
export default function LabPage() {
  if (process.env.NODE_ENV === "production") notFound();
  return <LabClient />;
}
