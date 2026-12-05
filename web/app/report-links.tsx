import { NOT_AFFILIATED } from "@/lib/chesscom/copy";

/** The guest report links on the signed-out landing page, one per site. */
export function ReportLinks() {
  return (
    <div data-testid="report-links" className="flex flex-col items-start gap-1">
      <p>
        Try a free report first:{" "}
        <a className="underline" href="/report?site=lichess">
          Lichess
        </a>{" "}
        or{" "}
        <a className="underline" href="/report?site=chesscom">
          Chess.com
        </a>
      </p>
      <p className="text-muted-foreground text-sm">{NOT_AFFILIATED}</p>
    </div>
  );
}
