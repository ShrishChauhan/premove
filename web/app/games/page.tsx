import { Suspense } from "react";

import { GamesClient } from "@/app/games/games-client";

/**
 * The games list (design row D22). The browser loads it from the API, which checks auth, so
 * the page reads no cookie.
 */
export default function GamesPage() {
  return (
    <main className="mx-auto flex min-h-screen max-w-xl flex-col gap-4 p-6">
      <Suspense fallback={<p>Loading…</p>}>
        <GamesClient />
      </Suspense>
    </main>
  );
}
