import { notFound } from "next/navigation";

import { LabClient } from "@/app/lab/lab-client";

/**
 * Engine lab page: imports a user's games and analyzes them with the engine pool.
 *
 * It is a developer tool, not a product page. A production build returns 404, so `/lab`
 * never ships.
 */
export default function LabPage() {
  if (process.env.NODE_ENV === "production") notFound();
  return <LabClient />;
}
