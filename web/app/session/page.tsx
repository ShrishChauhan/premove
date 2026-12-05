import { Suspense } from "react";

import { SessionClient } from "@/app/session/session-client";

/**
 * Today's session page. The browser loads the session from the API, which checks auth, so the
 * page reads no cookie.
 */
export default function SessionPage() {
  return (
    <main className="mx-auto flex min-h-dvh max-w-[430px] flex-col gap-4 p-6">
      <Suspense fallback={<p className="label-muted">Loading…</p>}>
        <SessionClient />
      </Suspense>
    </main>
  );
}
