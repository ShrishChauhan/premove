import { cookies } from "next/headers";
import { Suspense } from "react";

import { AccountView } from "@/app/account/account-view";
import { getLinkedAccounts } from "@/lib/auth/linked";
import { getMe } from "@/lib/auth/me";
import { sessionCookieHeader } from "@/lib/auth/session-cookie";

async function AccountFromApi() {
  // Cache Components is on. The cookie is read here, inside Suspense.
  const apiUrl = process.env.API_URL ?? "http://127.0.0.1:8000";
  const cookie = sessionCookieHeader(await cookies());
  const me = await getMe(apiUrl, cookie);
  if (typeof me === "string") return <AccountView me={me} />;
  return <AccountView me={me} linked={await getLinkedAccounts(apiUrl, cookie)} />;
}

/** Account page: linked accounts, the data download and account deletion. Later sessions add the design. */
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
