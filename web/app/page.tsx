import { cookies } from "next/headers";
import { Suspense } from "react";

import { AnalyzeOnOpen } from "@/app/analyze-on-open";
import { ClearDeviceData } from "@/app/clear-device-data";
import { FocusLink } from "@/app/focus-link";
import { GuestUpload } from "@/app/guest-upload";
import { ReportLinks } from "@/app/report-links";
import { SignIn } from "@/app/sign-in";
import { getLinkedAccounts } from "@/lib/auth/linked";
import { getMe, signedInText } from "@/lib/auth/me";
import { sessionCookieHeader } from "@/lib/auth/session-cookie";
import { NOT_AFFILIATED } from "@/lib/chesscom/copy";

type SearchParams = Promise<Record<string, string | string[] | undefined>>;

async function Account({ searchParams }: { searchParams: SearchParams }) {
  // Cache Components is on. Cookies and searchParams are read here, inside Suspense.
  const [cookieStore, params] = await Promise.all([cookies(), searchParams]);
  const apiUrl = process.env.API_URL ?? "http://127.0.0.1:8000";
  const cookie = sessionCookieHeader(cookieStore);
  const me = await getMe(apiUrl, cookie);

  if (me === "unreachable") return <p>Sign-in is not available right now.</p>;
  if (me === "signed-out") {
    return (
      <>
        {params.signin === "failed" && <p data-testid="signin-error">Sign-in failed. Try again.</p>}
        {params.signin === "age" && (
          <p data-testid="signin-age">Confirm you are 18 or older to sign in.</p>
        )}
        {params.signin === "unavailable" && (
          <p data-testid="signin-unavailable">Google sign-in is not set up yet.</p>
        )}
        {params.deleted === "1" && (
          <>
            <p data-testid="deleted-notice">Your account and data were deleted.</p>
            <ClearDeviceData />
          </>
        )}
        <SignIn />
        <ReportLinks />
      </>
    );
  }
  // An unreachable list shows no prompt. The account page says what failed.
  const linked = await getLinkedAccounts(apiUrl, cookie);
  return (
    <>
      <p>{signedInText(me)}</p>
      {Array.isArray(linked) && linked.length === 0 && (
        <div data-testid="link-chesscom" className="flex flex-col items-start gap-1">
          <a className="underline" href="/account">
            Link your Chess.com username
          </a>
          <p className="text-muted-foreground text-sm">{NOT_AFFILIATED}</p>
        </div>
      )}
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
      <div className="flex gap-3">
        <a className="underline" href="/setup">
          Training settings
        </a>
        <a className="underline" href="/account">
          Account
        </a>
      </div>
      {/* A plain form post. The API clears the cookie and redirects back here. */}
      <form action="/api/auth/sign-out" method="post">
        <button className="underline" type="submit">
          Sign out
        </button>
      </form>
    </>
  );
}

/** Landing page, with the sign-in state. */
export default function Page({ searchParams }: { searchParams: SearchParams }) {
  return (
    <main className="mx-auto flex min-h-screen max-w-xl flex-col justify-center gap-2 p-6">
      <h1 className="text-3xl font-semibold">Premove</h1>
      <p className="text-muted-foreground">
        Ten minutes of chess training a day, built from your games.
      </p>
      <p className="text-muted-foreground">Premove is for players 18 and older.</p>
      <a className="text-muted-foreground self-start text-sm underline" href="/privacy">
        Privacy
      </a>
      <Suspense fallback={<p className="text-muted-foreground">Checking sign-in…</p>}>
        <Account searchParams={searchParams} />
      </Suspense>
    </main>
  );
}
