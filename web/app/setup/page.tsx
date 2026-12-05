import { cookies } from "next/headers";
import { Suspense } from "react";

import { SetupForm } from "@/app/setup/setup-form";
import { SignIn } from "@/app/sign-in";
import { sessionCookieHeader } from "@/lib/auth/session-cookie";
import { getTrainingSettings } from "@/lib/setup/training-settings";

async function SetupFromApi() {
  // Cache Components is on. The cookie is read here, inside Suspense.
  const settings = await getTrainingSettings(
    process.env.API_URL ?? "http://127.0.0.1:8000",
    sessionCookieHeader(await cookies()),
  );

  if (settings === "unreachable") {
    return <p className="notice-error">Setup is not available right now.</p>;
  }
  if (settings === "signed-out") {
    return (
      <>
        <p className="label-muted">Sign in to set up training.</p>
        <SignIn />
      </>
    );
  }
  return <SetupForm saved={settings === "not-set" ? null : settings} />;
}

/** Setup page: the training settings (D2), styled after the v1 Account screen 16. */
export default function SetupPage() {
  return (
    <main className="mx-auto flex min-h-dvh max-w-[430px] flex-col gap-5 p-6">
      <h1 className="font-display mt-6 text-[32px] leading-tight tracking-[-0.01em]">
        Training settings
      </h1>
      <Suspense fallback={<p className="label-muted">Loading…</p>}>
        <SetupFromApi />
      </Suspense>
    </main>
  );
}
