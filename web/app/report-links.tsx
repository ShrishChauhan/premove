import { NOT_AFFILIATED } from "@/lib/chesscom/copy";

/** The guest report links on the signed-out landing page, one per site. */
export function ReportLinks() {
  return (
    <div data-testid="report-links" className="flex flex-col gap-1 text-sm">
      <p className="text-muted-foreground">
        Try a free report first:{" "}
        <a className="link" href="/report?site=lichess">
          Lichess
        </a>{" "}
        or{" "}
        <a className="link" href="/report?site=chesscom">
          Chess.com
        </a>
      </p>
      <p className="text-muted-foreground text-xs">{NOT_AFFILIATED}</p>
    </div>
  );
}
