import { connection } from "next/server";
import { Suspense } from "react";

import { type ApiHealth, getApiHealth } from "@/app/status/health";

const MESSAGES: Record<ApiHealth, string> = {
  ok: "API: ok, Postgres: up",
  "postgres-down": "API: ok, Postgres: down",
  unreachable: "API: unreachable",
};

async function ApiStatus() {
  // Cache Components is on. connection() makes this fetch run per request, not at build.
  await connection();
  const health = await getApiHealth(process.env.API_URL ?? "http://127.0.0.1:8000");
  return <p>{MESSAGES[health]}</p>;
}

/** Status page: shows whether the API and Postgres are up. */
export default function StatusPage() {
  return (
    <main className="mx-auto flex min-h-screen max-w-xl flex-col justify-center gap-2 p-6">
      <h1 className="text-3xl font-semibold">Status</h1>
      <Suspense fallback={<p className="text-muted-foreground">Checking the API…</p>}>
        <ApiStatus />
      </Suspense>
    </main>
  );
}
