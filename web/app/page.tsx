import { cookies } from "next/headers";
import { Suspense } from "react";

import { AnalyzeOnOpen } from "@/app/analyze-on-open";
import { CalibrationLine } from "@/app/calibration-line";
import { ClearDeviceData } from "@/app/clear-device-data";
import { FocusLink } from "@/app/focus-link";
import { GameReceipt } from "@/app/game-receipt";
import { GuestUpload } from "@/app/guest-upload";
import { Horizon } from "@/app/horizon";
import { MondayColumn } from "@/app/monday-column";
import { ReportLinks } from "@/app/report-links";
import { SignIn } from "@/app/sign-in";
import { ThinStart } from "@/app/thin-start";
import { TodayFocus } from "@/app/today-focus";
import { WeekJourney } from "@/app/week-journey";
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

  if (me === "unreachable") {
    return <p className="notice text-muted-foreground">Sign-in is not available right now.</p>;
  }
  if (me === "signed-out") {
    return (
      <>
        {params.signin === "failed" && (
          <p data-testid="signin-error" role="status" className="notice-error">
            Sign-in failed. Try again.
          </p>
        )}
        {params.signin === "age" && (
          <p data-testid="signin-age" role="status" className="notice">
            Confirm you are 18 or older to sign in.
          </p>
        )}
        {params.signin === "unavailable" && (
          <p data-testid="signin-unavailable" role="status" className="notice">
            Google sign-in is not set up yet.
          </p>
        )}
        {params.deleted === "1" && (
          <>
            <p data-testid="deleted-notice" role="status" className="notice">
              Your account and data were deleted.
            </p>
            <ClearDeviceData />
          </>
        )}
        <a className="btn-primary w-full" href="/report?site=lichess">
          Get your free report
        </a>
        <ReportLinks />
        <div className="mt-4 border-t pt-6">
          <SignIn />
        </div>
      </>
    );
  }
  // An unreachable list shows no prompt. The account page says what failed.
  const linked = await getLinkedAccounts(apiUrl, cookie);
  return (
    <>
      <p className="font-semibold">{signedInText(me)}</p>
      {Array.isArray(linked) && linked.length === 0 && (
        <div data-testid="link-chesscom" className="notice flex flex-col items-start gap-1">
          <a className="link" href="/account">
            Link your Chess.com username
          </a>
          <p className="text-muted-foreground text-sm">{NOT_AFFILIATED}</p>
        </div>
      )}
      <GuestUpload />
      <AnalyzeOnOpen />
      <MondayColumn />
      <ThinStart />
      <GameReceipt />
      <TodayFocus />
      <FocusLink>
        <a className="btn-primary w-full" href="/session">
          Today&apos;s session
        </a>
      </FocusLink>
      <WeekJourney />
      <CalibrationLine />
      <a className="btn-secondary w-full" href="/collection">
        Collection
      </a>
      <a className="btn-secondary w-full" href="/games">
        Your games
      </a>
      <div className="flex flex-wrap gap-x-5 gap-y-2 pt-2 text-sm">
        <a className="link" href="/setup">
          Training settings
        </a>
        <a className="link" href="/account">
          Account
        </a>
        {/* A plain form post. The API clears the cookie and redirects back here. */}
        <form action="/api/auth/sign-out" method="post">
          <button className="link" type="submit">
            Sign out
          </button>
        </form>
      </div>
    </>
  );
}

/** Landing page, with the sign-in state. */
export default function Page({ searchParams }: { searchParams: SearchParams }) {
  return (
    <main className="mx-auto flex min-h-screen max-w-[480px] flex-col px-6 pb-12">
      <Horizon />
      {/* The horizon fades out above the text. Text never sits on the board. */}
      <p className="eyebrow">Training from your own games</p>
      <h1 className="font-display mt-3 text-[44px] leading-[1.02] tracking-[-0.025em]">Premove</h1>
      <p className="text-muted-foreground mt-3.5 text-base leading-[1.55] text-pretty">
        Ten minutes of chess training a day, built from your games.
      </p>
      <p className="text-muted-foreground mt-2 text-sm">Premove is for players 18 and older.</p>
      <a className="text-muted-foreground mt-1 self-start text-sm underline" href="/privacy">
        Privacy
      </a>
      <div className="mt-6 flex flex-col gap-3">
        <Suspense fallback={<p className="text-muted-foreground">Checking sign-in…</p>}>
          <Account searchParams={searchParams} />
        </Suspense>
      </div>
    </main>
  );
}
