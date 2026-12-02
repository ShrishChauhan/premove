import { Suspense } from "react";

import { FocusClient } from "@/app/focus/focus-client";

/**
 * The Focus page: the weekly check-in. The browser loads it from the API, which checks auth,
 * so the page reads no cookie.
 */
export default function FocusPage() {
  return (
    <main className="mx-auto flex min-h-screen max-w-xl flex-col gap-2 p-6">
      <Suspense fallback={<p>Loading…</p>}>
        <FocusClient />
      </Suspense>
    </main>
  );
}
