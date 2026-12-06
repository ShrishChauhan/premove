import type { CSSProperties } from "react";

/** The knight route on the landing horizon, in order. Each step is a knight move. */
export const ROUTE = ["b1", "c3", "e4", "g5", "h7", "f8", "d7", "b6"] as const;

const FILES = "abcdefgh";
const WIDTH = 390;
const HEIGHT = 320;

/**
 * Projects a board point to the picture. `u` runs along the files (0 to 8) and `v` along the
 * ranks (0 at the near edge, 8 at the horizon). Far ranks shrink toward the centre.
 * Same projection as the design file "Premove Design System v1".
 * @param u Position along the files, 0 to 8.
 * @param v Position along the ranks, 0 to 8.
 */
function project(u: number, v: number): [number, number] {
  const depth = 1 + v * 0.18;
  return [195 + ((u - 4) * 65) / depth, 59 + 246 / depth];
}

/**
 * The four corners of a square, as SVG points.
 * @param file File index, 0 for a.
 * @param rank Rank number, 1 to 8.
 * @param inset Square widths to shrink each side by.
 */
function quad(file: number, rank: number, inset = 0): string {
  return [
    project(file + inset, rank - 1 + inset),
    project(file + 1 - inset, rank - 1 + inset),
    project(file + 1 - inset, rank - inset),
    project(file + inset, rank - inset),
  ]
    .map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`)
    .join(" ");
}

const SQUARES = Array.from({ length: 64 }, (_, i) => ({ file: i >> 3, rank: (i & 7) + 1 }));
const STOPS = ROUTE.map((square) => {
  const file = FILES.indexOf(square.charAt(0));
  const rank = Number(square.charAt(1));
  const [x, y] = project(file + 0.5, rank - 0.5);
  return { square, file, rank, x, y, depth: 1 + (rank - 0.5) * 0.18 };
});
const [HORIZON_LEFT, HORIZON_Y] = project(0, 8);
const [HORIZON_RIGHT] = project(8, 8);

/**
 * Trace props for a lit route part. `--hz-i` is its place in the trace: marks at whole
 * numbers, steps halfway between their two marks. globals.css turns it into a delay.
 * @param order Place in the trace.
 */
function trace(order: number): { className: string; style: CSSProperties } {
  return { className: "hz-trace", style: { "--hz-i": order } as CSSProperties };
}

/**
 * How many route squares a session lights: 8 times the solved share, rounded.
 * Any solve lights at least 1. A session with any unsolved item lights at most 7.
 * @param solved Items solved without a skip.
 * @param total Items counted, without dropped ones.
 */
export function litSquares(solved: number, total: number): number {
  if (total <= 0 || solved <= 0) return 0;
  if (solved >= total) return ROUTE.length;
  return Math.min(ROUTE.length - 1, Math.max(1, Math.round((ROUTE.length * solved) / total)));
}

/**
 * The tilted board behind the landing hero, with the knight route drawn in purple.
 * Decoration only. It fades to the page colour before the text starts.
 * Lit marks and steps fade in once, in route order, when it mounts (CSS in globals.css).
 * With reduced motion, or before the CSS loads, it shows the final frame at once.
 * @param props - The component props.
 * @param props.lit - Route squares to light, from b1 on. Unlit ones draw dim and dashed.
 */
export function Horizon({ lit = ROUTE.length }: { lit?: number }) {
  return (
    <div aria-hidden="true" className="pointer-events-none mx-auto w-full max-w-[390px]">
      <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} className="block h-auto w-full overflow-visible">
        <defs>
          <radialGradient id="pm-hz-glow">
            <stop offset="0" className="hz-glow-core" />
            <stop offset="0.55" className="hz-glow-mid" />
            <stop offset="1" className="hz-glow-edge" />
          </radialGradient>
          <linearGradient
            id="pm-hz-route"
            gradientUnits="userSpaceOnUse"
            x1="40"
            y1="0"
            x2="350"
            y2="0"
          >
            <stop offset="0" className="hz-accent-from" />
            <stop offset="1" className="hz-accent-to" />
          </linearGradient>
          <linearGradient
            id="pm-hz-fade"
            gradientUnits="userSpaceOnUse"
            x1="0"
            y1="160"
            x2="0"
            y2="305"
          >
            <stop offset="0" stopColor="#fff" />
            <stop offset="0.4" stopColor="#fff" stopOpacity="0.75" />
            <stop offset="1" stopColor="#fff" stopOpacity="0" />
          </linearGradient>
          <linearGradient id="pm-hz-glow-fade" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor="#fff" />
            <stop offset="0.65" stopColor="#fff" />
            <stop offset="1" stopColor="#fff" stopOpacity="0" />
          </linearGradient>
          <mask
            id="pm-hz-board"
            maskUnits="userSpaceOnUse"
            x="0"
            y="0"
            width={WIDTH}
            height={HEIGHT}
          >
            <rect width={WIDTH} height={HEIGHT} fill="url(#pm-hz-fade)" />
          </mask>
          <mask id="pm-hz-sky" maskUnits="userSpaceOnUse" x="0" y="0" width={WIDTH} height="230">
            <rect width={WIDTH} height="230" fill="url(#pm-hz-glow-fade)" />
          </mask>
        </defs>
        <ellipse
          cx="195"
          cy="175"
          rx="255"
          ry="105"
          fill="url(#pm-hz-glow)"
          mask="url(#pm-hz-sky)"
        />
        <g mask="url(#pm-hz-board)">
          {SQUARES.map(({ file, rank }) => (
            <polygon
              key={`${file}-${rank}`}
              data-square={`${FILES.charAt(file)}${rank}`}
              points={quad(file, rank)}
              className={(file + rank) % 2 === 1 ? "hz-cell-dark" : "hz-cell-light"}
              strokeWidth="0.6"
            />
          ))}
          <line
            x1={HORIZON_LEFT}
            y1={HORIZON_Y}
            x2={HORIZON_RIGHT}
            y2={HORIZON_Y}
            className="hz-line"
            strokeWidth="0.8"
          />
        </g>
        {STOPS.slice(1).map((to, i) => {
          const from = STOPS[i] ?? to;
          const on = i + 1 < lit;
          return (
            <g
              key={to.square}
              data-step={i + 1}
              data-lit={on || undefined}
              {...(on ? trace(i + 0.5) : {})}
            >
              {on ? (
                <>
                  <line
                    x1={from.x}
                    y1={from.y}
                    x2={to.x}
                    y2={to.y}
                    className="hz-step-glow"
                    strokeWidth="5"
                    strokeLinecap="round"
                  />
                  <line
                    x1={from.x}
                    y1={from.y}
                    x2={to.x}
                    y2={to.y}
                    stroke="url(#pm-hz-route)"
                    strokeWidth="1.4"
                    strokeLinecap="round"
                  />
                </>
              ) : (
                <line
                  x1={from.x}
                  y1={from.y}
                  x2={to.x}
                  y2={to.y}
                  className="hz-step-off"
                  strokeWidth="1"
                  strokeDasharray="2 3"
                  strokeLinecap="round"
                />
              )}
            </g>
          );
        })}
        {STOPS.map(({ square, file, rank, x, y, depth }, i) => {
          const on = i < lit;
          return (
            <g
              key={square}
              data-route={square}
              data-lit={on || undefined}
              {...(on ? trace(i) : {})}
            >
              <polygon
                points={quad(file, rank, 0.07)}
                className={on ? "hz-mark" : "hz-mark-off"}
                strokeWidth={on ? 1 : 0.8}
              />
              <circle
                cx={x}
                cy={y}
                r={Math.max(1.3, 2.6 / depth)}
                className={on ? "hz-dot" : "hz-dot-off"}
              />
            </g>
          );
        })}
      </svg>
    </div>
  );
}
