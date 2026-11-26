import { Suspense } from "react";

import { SessionClient } from "@/app/session/session-client";

/**
 * Today's session page. The browser loads the session from the API, which checks auth, so the
 * page reads no cookie.
 */
export default function SessionPage() {
  return (
    <main className="mx-auto flex min-h-screen max-w-xl flex-col gap-2 p-6">
      <Suspense fallback={<p>Loading…</p>}>
        <SessionClient />
      </Suspense>
    </main>
  );
}
