import { Suspense } from "react";

import { ReportClient } from "@/app/report/report-client";

async function ReportFromUrl({ searchParams }: Pick<PageProps<"/report">, "searchParams">) {
  // Cache Components is on. Reading searchParams makes this part run per request.
  const { user } = await searchParams;
  return <ReportClient initialUser={typeof user === "string" ? user : ""} />;
}

/**
 * Report page: the report flow on plain screens (C7a). C7 and C8 build the design.
 *
 * `?user=` holds the Lichess username, so a reload can show the saved report.
 *
 * @param props - The page props. Only `searchParams.user` is read.
 */
export default function ReportPage(props: PageProps<"/report">) {
  return (
    <Suspense fallback={<p className="p-6">Loading…</p>}>
      <ReportFromUrl searchParams={props.searchParams} />
    </Suspense>
  );
}
