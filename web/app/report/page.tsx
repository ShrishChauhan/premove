import { Suspense } from "react";

import { ReportClient } from "@/app/report/report-client";

async function ReportFromUrl({ searchParams }: Pick<PageProps<"/report">, "searchParams">) {
  // Cache Components is on. Reading searchParams makes this part run per request.
  const { site, user } = await searchParams;
  // A missing or unknown site is Lichess, so links saved before still work.
  return (
    <ReportClient
      initialSite={site === "chesscom" ? "chesscom" : "lichess"}
      initialUser={typeof user === "string" ? user : ""}
    />
  );
}

/**
 * Report page: the report flow on plain screens (C7a). C7 and C8 build the design.
 *
 * `?site=` holds the report site, `lichess` or `chesscom`. `?user=` holds the username on it.
 * A reload shows the saved report.
 *
 * @param props - The page props. Only `searchParams.site` and `searchParams.user` are read.
 */
export default function ReportPage(props: PageProps<"/report">) {
  return (
    <Suspense fallback={<p className="p-6">Loading…</p>}>
      <ReportFromUrl searchParams={props.searchParams} />
    </Suspense>
  );
}
