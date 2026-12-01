import { Suspense } from "react";

import { CollectionClient } from "@/app/collection/collection-client";

/**
 * The Collection page: the concept cards a player has met. The browser loads it from the API,
 * which checks auth, so the page reads no cookie.
 */
export default function CollectionPage() {
  return (
    <main className="mx-auto flex min-h-screen max-w-xl flex-col gap-2 p-6">
      <Suspense fallback={<p>Loading…</p>}>
        <CollectionClient />
      </Suspense>
    </main>
  );
}
