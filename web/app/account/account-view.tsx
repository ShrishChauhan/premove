import { DeleteForm } from "@/app/account/delete-form";
import { LinkedAccounts } from "@/app/account/linked-accounts";
import { SignIn } from "@/app/sign-in";
import type { LinkedAccount } from "@/lib/auth/linked";
import { type MeResult, signedInText } from "@/lib/auth/me";

/**
 * The account screen: the linked accounts, the data download and the account deletion.
 *
 * @param props - The component props.
 * @param props.me - Who the visitor is, from `getMe`.
 * @param props.linked - The linked accounts, from `getLinkedAccounts`.
 */
export function AccountView({
  me,
  linked = "unreachable",
}: {
  me: MeResult;
  linked?: LinkedAccount[] | "unreachable";
}) {
  if (me === "unreachable") return <p>Your account is not available right now.</p>;
  if (me === "signed-out") {
    return (
      <>
        <p>Sign in to manage your account.</p>
        <SignIn />
      </>
    );
  }
  return (
    <>
      <p>{signedInText(me)}</p>
      {linked === "unreachable" ? (
        <p>Linked accounts are not available right now.</p>
      ) : (
        <LinkedAccounts accounts={linked} />
      )}
      <section className="flex flex-col items-start gap-1">
        <h2 className="text-xl font-semibold">Your data</h2>
        <p className="text-muted-foreground">
          The download leaves out engine analysis and raw game text. It keeps your Lichess game ids,
          so you can fetch the games from Lichess.
        </p>
        <a className="underline" href="/api/me/export">
          Download my data
        </a>
      </section>
      <section className="flex flex-col items-start gap-1">
        <h2 className="text-xl font-semibold">Delete your account</h2>
        <p className="text-muted-foreground">
          This deletes your account, your imported games, your plan, sessions and progress at once.
          It cannot be undone.
        </p>
        <DeleteForm />
      </section>
      <a className="underline" href="/privacy">
        Privacy
      </a>
    </>
  );
}
