import type { ReactNode } from "react";

import { NOT_AFFILIATED } from "@/lib/chesscom/copy";

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-1">
      <h2 className="text-xl font-semibold">{title}</h2>
      {children}
    </section>
  );
}

/**
 * Privacy page: what Premove stores and how to download or delete it (F6). Static text.
 * "What we store" lists every table in `USER_TABLES` (`api/src/premove/privacy/tables.py`).
 */
export default function PrivacyPage() {
  return (
    <main className="mx-auto flex min-h-screen max-w-xl flex-col justify-center gap-4 p-6">
      <h1 className="text-3xl font-semibold">Privacy</h1>
      <Section title="Who can use Premove">
        <p>Premove is for players 18 and older. You confirm this each time you sign in.</p>
      </Section>
      <Section title="What we store when you sign in">
        <ul className="list-disc pl-5">
          <li>Your Lichess username and account id, your time zone and when you confirmed 18+.</li>
          <li>If you sign in with Google: your Google account id and email address.</li>
          <li>
            The Lichess games we import: their ids, moves and game text, and our engine analysis of
            them.
          </li>
          <li>
            If you link Chess.com: your Chess.com username, and the public games we import: their
            ids, moves and game text, and our engine analysis. We do not keep Chess.com&apos;s
            accuracy scores.
          </li>
          <li>Training positions made from your games.</li>
          <li>
            Your training plan, settings, weekly focus, sessions, answers, skill scores and the
            concept cards you unlocked.
          </li>
          <li>Usage events, such as a session started or finished, with small details.</li>
          <li>Sign-in sessions.</li>
          <li>A push subscription, only if you turn on reminders.</li>
        </ul>
      </Section>
      <Section title="Why">
        <p>To build your daily session from your own games and to track your progress.</p>
      </Section>
      <Section title="Without an account">
        <p>
          A guest report reads public Lichess or Chess.com games from your browser. Games you
          analyze as a guest stay on your device. If you then sign in, that report and your first
          session&apos;s answers move to your account.
        </p>
      </Section>
      <Section title="Lichess access">
        <p>
          Premove does not keep a Lichess access token. It reads your username at sign-in, then
          gives the token back.
        </p>
      </Section>
      <Section title="Chess.com access">
        <p>
          Premove reads your public Chess.com games from your browser. It holds no Chess.com login.
          If you change the linked username, Premove removes the old name&apos;s games.
        </p>
        <p>{NOT_AFFILIATED}</p>
      </Section>
      <Section title="Google access">
        <p>
          Premove does not keep a Google access token. It reads your account id and email at
          sign-in. Remove access in your Google account settings.
        </p>
      </Section>
      <Section title="Coach text">
        <p>
          When the coach is on, it sends a board position, the move and engine facts to an AI text
          service. It does not send your name or username.
        </p>
      </Section>
      <Section title="Download your data">
        <p>
          The{" "}
          <a className="underline" href="/account">
            Account
          </a>{" "}
          page gives one JSON file. It leaves out engine analysis and raw game text. It keeps your
          Lichess and Chess.com game ids, so you can fetch the games from each site.
        </p>
      </Section>
      <Section title="Delete your account">
        <p>
          The Account page deletes your account and all your data at once. Your games stay on
          Lichess and Chess.com. On the device you delete from, Premove also clears its guest data.
        </p>
      </Section>
      <Section title="Backups">
        <p>Deleted data leaves our backups within 8 weeks.</p>
      </Section>
    </main>
  );
}
