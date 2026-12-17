import type { Area, Center, LeakId, Rate, Report } from "@premove/chess-core";

import { LeakBoard } from "@/app/report/leak-board";
import { count, NOT_ENOUGH, percent, rateText, slideText } from "@/lib/report/format";

/*
 * Card copy rule. Every rate line names its count and its total, for example
 * "27 in 21 of 46 games" or "186 of 990". A rate on a thin sample makes no claim: it says
 * "Not enough data yet" through rateText. New card copy (F3 too) follows this rule.
 */

/** What each leak counts, read before "in N of M games". */
const LEAK_TEXT: Record<LeakId, string> = {
  "hangs-piece": "pieces left hanging",
  "missed-capture": "free captures left on the board",
  "rushed-critical": "critical moves rushed",
  "time-trouble": "errors with under 30 s left",
  "missed-mate": "mates left on the board",
};

const AREA_NAME: Record<Area, string> = {
  middlegame: "Middlegame",
  endgame: "Endgame",
  sharp: "Sharp positions",
  "time-pressure": "Time pressure",
};

const CENTER_NAME: Record<Center, string> = {
  open: "Errors, open centre",
  closed: "Errors, closed centre",
  mixed: "Errors, mixed centre",
};

function Stat({ value, label }: { value: string; label: string }) {
  return (
    <div className="card">
      <p className="font-display text-[30px] leading-none tabular-nums">{value}</p>
      <p className="text-muted-foreground mt-1.5 text-[13px]">{label}</p>
    </div>
  );
}

/** One rate row: label left, the percent and its count with total right. */
function RateRow({ id, label, rate }: { id: string; label: string; rate: Rate }) {
  const shown = percent(rate);
  return (
    <li
      data-testid={`rate-${id}`}
      className="flex items-baseline justify-between gap-4 border-b py-3 last:border-b-0"
    >
      <span className="text-sm">{label}</span>
      {shown ? (
        <span className="text-right">
          <span className="font-display text-lg tabular-nums">{shown}</span>{" "}
          <span className="text-muted-foreground text-[13px] tabular-nums">{rateText(rate)}</span>
        </span>
      ) : (
        <span className="text-muted-foreground text-right text-[13px]">{NOT_ENOUGH}</span>
      )}
    </li>
  );
}

function Card({ id, title, children }: { id: string; title: string; children: React.ReactNode }) {
  return (
    <section data-testid={`report-${id}`} aria-labelledby={`${id}-title`} className="card">
      <h2 id={`${id}-title`} className="font-display text-xl">
        {title}
      </h2>
      {children}
    </section>
  );
}

function LeakCard({ report }: { report: Report }) {
  const leak = report.leak.leak;
  const position = leak?.position;
  const text = leak ? LEAK_TEXT[leak.id] : "";
  const toMove = position?.fen.split(" ")[1] === "w" ? "White" : "Black";
  return (
    <section data-testid="report-leak" aria-labelledby="leak-title" className="card">
      <h2 id="leak-title" className="eyebrow">
        Your biggest leak
      </h2>
      {leak ? (
        <>
          <p className="font-display mt-3 text-[56px] leading-none tabular-nums">
            {count(leak.moves)}
          </p>
          <p className="font-display mt-2 text-lg leading-snug">
            {`${text} in ${count(leak.games)} of ${count(report.sample.games)} games`}
          </p>
          {position && (
            <div className="mt-5">
              <LeakBoard
                fen={position.fen}
                color={position.color}
                caption={`Your biggest leak: ${text}`}
              />
              <p className="text-muted-foreground mt-3 text-sm">
                {`${toMove} to move. Find the move you missed.`}
              </p>
            </div>
          )}
        </>
      ) : (
        <p className="text-muted-foreground mt-3 text-sm">
          No habit repeats often enough to call it a leak yet.
        </p>
      )}
      {report.leak.slide && (
        <p data-testid="report-slide" className="mt-4 border-t pt-4 text-sm">
          {slideText(report.leak.slide)}
        </p>
      )}
    </section>
  );
}

/**
 * The report as cards: summary, biggest leak with its position, style, clock and areas.
 *
 * @param props - The component props.
 * @param props.report - A partial or full report.
 */
export function ReportCards({ report }: { report: Report }) {
  const { sample, style, clock, perception } = report;
  return (
    <div className="flex flex-col gap-4">
      <div data-testid="report-summary" className="grid grid-cols-3 gap-3">
        <Stat value={count(sample.games)} label="games" />
        <Stat value={count(sample.positions)} label="moves analyzed" />
        <Stat value={count(report.leak.leak?.moves ?? 0)} label="leak moves" />
      </div>
      <LeakCard report={report} />
      <Card id="style" title="Your style">
        <ul className="mt-2">
          <RateRow id="critical" label="Critical positions" rate={style.criticalShare} />
          {(["open", "closed", "mixed"] as const).map((center) => (
            <RateRow
              key={center}
              id={center}
              label={CENTER_NAME[center]}
              rate={style.centers[center]}
            />
          ))}
        </ul>
      </Card>
      <Card id="clock" title="Your clock">
        <ul className="mt-2">
          <RateRow id="rushed-critical" label="Rushed critical moves" rate={clock.rushedCritical} />
          <RateRow
            id="blunders-low-clock"
            label="Blunders under 30 s"
            rate={clock.blundersLowClock}
          />
          <RateRow
            id="blunders-with-time"
            label="Blunders with time left"
            rate={clock.blundersWithTime}
          />
        </ul>
      </Card>
      <Card id="areas" title="Your areas">
        <p className="text-muted-foreground mt-1 text-[13px]">Error rate in each area</p>
        <ul className="mt-2">
          {(Object.keys(AREA_NAME) as Area[]).map((area) => (
            <RateRow key={area} id={area} label={AREA_NAME[area]} rate={perception.areas[area]} />
          ))}
        </ul>
        {perception.strongest && perception.weakest && (
          <p className="mt-3 text-sm">
            {`Strongest: ${AREA_NAME[perception.strongest]}. Weakest: ${AREA_NAME[perception.weakest]}.`}
          </p>
        )}
      </Card>
    </div>
  );
}
