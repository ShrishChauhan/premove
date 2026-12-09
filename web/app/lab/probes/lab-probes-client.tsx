"use client";

import { useState } from "react";

import { type ProbeRun, runProbes } from "@/lib/coach/probes";
import { ENGINE_URL, startEngine } from "@/lib/engine/worker-engine";

/** Three positions with many pieces, so the probe count is near the worst case. */
const FIXTURES = [
  "r1bq1rk1/pp2bppp/2n1pn2/3p4/2PP4/2N1PN2/PP3PPP/R2QKB1R w KQ - 0 9",
  "r2q1rk1/1b2bppp/p1n1pn2/1p6/3P4/P1NBPN2/1P3PPP/R1BQ1RK1 w - - 0 12",
  "2r2rk1/pp1bqppp/2n1pn2/3p4/3P4/2PBPN2/P1Q2PPP/R1B2RK1 w - - 4 14",
];

type Measure = { device: string; loadMs: number; runs: ProbeRun[] };

/** Runs the probes once per fixture and shows the counts and engine times. */
export function LabProbesClient() {
  const [busy, setBusy] = useState(false);
  const [measure, setMeasure] = useState<Measure>();
  const [error, setError] = useState<string>();

  async function run() {
    setBusy(true);
    setError(undefined);
    const engine = await startEngine(ENGINE_URL);
    try {
      const runs: ProbeRun[] = [];
      for (const fen of FIXTURES) runs.push(await runProbes(engine, fen));
      const device = `${navigator.userAgent} · ${navigator.hardwareConcurrency} cores`;
      setMeasure({ device, loadMs: engine.loadMs, runs });
    } catch (e) {
      setError(String(e));
    } finally {
      engine.quit();
      setBusy(false);
    }
  }

  return (
    <main>
      <h1>Probe lab</h1>
      <button type="button" onClick={run} disabled={busy}>
        {busy ? "Running" : "Run probes"}
      </button>
      {error && <p role="status">{error}</p>}
      {measure && (
        <table data-testid="probe-times">
          <caption>
            {measure.device}. Engine load {Math.round(measure.loadMs)} ms.
          </caption>
          <thead>
            <tr>
              <th>position</th>
              <th>probes</th>
              <th>total_ms</th>
              <th>slowest_ms</th>
            </tr>
          </thead>
          <tbody>
            {measure.runs.map((r, i) => (
              <tr key={r.fen}>
                <td>{i + 1}</td>
                <td>{r.results.length}</td>
                <td>{Math.round(r.totalMs)}</td>
                <td>{Math.round(Math.max(...r.results.map((x) => x.ms)))}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </main>
  );
}
