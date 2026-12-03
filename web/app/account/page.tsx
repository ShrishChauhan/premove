import { cookies } from "next/headers";
import { Suspense } from "react";

import { AccountView } from "@/app/account/account-view";
import { getMe } from "@/lib/auth/me";
import { sessionCookieHeader } from "@/lib/auth/session-cookie";

async function AccountFromApi() {
  // Cache Components is on. The cookie is read here, inside Suspense.
  const me = await getMe(
    process.env.API_URL ?? "http://127.0.0.1:8000",
    sessionCookieHeader(await cookies()),
  );
  return <AccountView me={me} />;
}

/** Account page: download your data or delete your account (F6). Later sessions add the design. */
export default function AccountPage() {
  return (
    <main className="mx-auto flex min-h-screen max-w-xl flex-col justify-center gap-4 p-6">
      <h1 className="text-3xl font-semibold">Account</h1>
      <Suspense fallback={<p className="text-muted-foreground">Loading…</p>}>
        <AccountFromApi />
      </Suspense>
    </main>
  );
}
