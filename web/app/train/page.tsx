import { Suspense } from "react";

import { TrainClient } from "@/app/train/train-client";

/**
 * The card session page (design row D10): 4 positions of one card's idea. The browser loads the
 * session from the API, which checks auth, so the page reads no cookie.
 */
export default function TrainPage() {
  return (
    <main className="mx-auto flex min-h-dvh max-w-[430px] flex-col gap-4 p-6">
      <Suspense fallback={<p className="label-muted">Loading…</p>}>
        <TrainClient />
      </Suspense>
    </main>
  );
}
