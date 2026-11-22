import { cookies } from "next/headers";
import { Suspense } from "react";

import { SetupForm } from "@/app/setup/setup-form";
import { getTrainingSettings } from "@/lib/setup/training-settings";

const SESSION_COOKIE = "premove_session";

async function SetupFromApi() {
  // Cache Components is on. The cookie is read here, inside Suspense.
  const session = (await cookies()).get(SESSION_COOKIE);
  const settings = await getTrainingSettings(
    process.env.API_URL ?? "http://127.0.0.1:8000",
    session ? `${SESSION_COOKIE}=${session.value}` : undefined,
  );

  if (settings === "unreachable") return <p>Setup is not available right now.</p>;
  if (settings === "signed-out") {
    return (
      <>
        <p>Sign in to set up training.</p>
        {/* A full page load, not client routing: the API redirects to Lichess. */}
        <a className="underline" href="/api/auth/lichess/start">
          Sign in with Lichess
        </a>
      </>
    );
  }
  return <SetupForm saved={settings === "not-set" ? null : settings} />;
}

/** Setup page: the training settings on a plain screen (D2). Later sessions add the design. */
export default function SetupPage() {
  return (
    <main className="mx-auto flex min-h-screen max-w-xl flex-col justify-center gap-4 p-6">
      <h1 className="text-3xl font-semibold">Training settings</h1>
      <Suspense fallback={<p className="text-muted-foreground">Loading…</p>}>
        <SetupFromApi />
      </Suspense>
    </main>
  );
}
