import { cookies } from "next/headers";
import { Suspense } from "react";

import { AnalyzeOnOpen } from "@/app/analyze-on-open";
import { FocusLink } from "@/app/focus-link";
import { GuestUpload } from "@/app/guest-upload";
import { getMe } from "@/lib/auth/me";

const SESSION_COOKIE = "premove_session";

type SearchParams = Promise<Record<string, string | string[] | undefined>>;

async function Account({ searchParams }: { searchParams: SearchParams }) {
  // Cache Components is on. Cookies and searchParams are read here, inside Suspense.
  const [cookieStore, params] = await Promise.all([cookies(), searchParams]);
  const session = cookieStore.get(SESSION_COOKIE);
  const me = await getMe(
    process.env.API_URL ?? "http://127.0.0.1:8000",
    session ? `${SESSION_COOKIE}=${session.value}` : undefined,
  );

  if (me === "unreachable") return <p>Sign-in is not available right now.</p>;
  if (me === "signed-out") {
    return (
      <>
        {params.signin === "failed" && <p data-testid="signin-error">Sign-in failed. Try again.</p>}
        {/* A full page load, not client routing: the API redirects to Lichess. */}
        <a className="underline" href="/api/auth/lichess/start">
          Sign in with Lichess
        </a>
      </>
    );
  }
  return (
    <>
      <p>Signed in as {me.username}</p>
      <GuestUpload />
      <AnalyzeOnOpen />
      <FocusLink>
        <a className="underline" href="/session">
          Today&apos;s session
        </a>
      </FocusLink>
      <a className="underline" href="/collection">
        Collection
      </a>
      <a className="underline" href="/setup">
        Training settings
      </a>
      {/* A plain form post. The API clears the cookie and redirects back here. */}
      <form action="/api/auth/sign-out" method="post">
        <button className="underline" type="submit">
          Sign out
        </button>
      </form>
    </>
  );
}

/** Landing page, with the Lichess sign-in state. */
export default function Page({ searchParams }: { searchParams: SearchParams }) {
  return (
    <main className="mx-auto flex min-h-screen max-w-xl flex-col justify-center gap-2 p-6">
      <h1 className="text-3xl font-semibold">Premove</h1>
      <p className="text-muted-foreground">
        Ten minutes of chess training a day, built from your games.
      </p>
      <Suspense fallback={<p className="text-muted-foreground">Checking sign-in…</p>}>
        <Account searchParams={searchParams} />
      </Suspense>
    </main>
  );
}
