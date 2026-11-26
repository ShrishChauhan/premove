import { notFound } from "next/navigation";

import { LabSessionClient } from "@/app/lab/session/lab-session-client";

/**
 * Session lab page: plays six fixture items and measures engine time per item.
 *
 * It is a developer tool, not a product page. A production build returns 404, so
 * `/lab/session` never ships.
 */
export default function LabSessionPage() {
  if (process.env.NODE_ENV === "production") notFound();
  return <LabSessionClient />;
}
