"use client";

import { useCallback, useEffect, useRef, useState } from "react";

/**
 * The three chart forms the seller's overview needs, drawn by hand.
 *
 * Hand-rolled rather than pulled from a charting library because this site
 * ships as a static export with three runtime dependencies (next, react,
 * react-dom) and a bundled chart library is heavier than everything else on the
 * page put together — for four small figures, on a phone, in Accra.
 *
 * Every figure here is a **single series of magnitudes over time or across
 * categories**, which is what lets the whole dashboard run on one hue. Two
 * series would need a categorical palette, and OkadaDrop's has exactly one
 * accent (Signal Green) to spend; a second invented hue would be off-brand and
 * would have to earn its colourblind separation. Where a second colour does
 * appear — a low-stock row in danger red — it is always beside a written label,
 * never carrying the meaning alone.
 *
 * The shared trick: the SVG stretches with `preserveAspectRatio="none"` so the
 * plot fills any width, and every stroke sets `vector-effect="non-scaling-
 * stroke"` so it stays 2px instead of being smeared by that stretch. Labels are
 * HTML *outside* the SVG, so they keep their real size on a 390px phone rather
 * than scaling down into illegibility with the plot.
 */

const money = (value: number) =>
  `GH₵ ${value.toLocaleString("en-GH", { maximumFractionDigits: 0 })}`;

/**
 * Which point the reader is asking about.
 *
 * Hover is a question only a mouse can ask. These sellers are on phones, and a
 * chart whose figures exist only on hover has no figures at all on the device
 * most of them own — so the same answer is reachable by tap and by drag, and a
 * tap anywhere else puts it away again. Kept in one hook because two charts
 * holding this state separately is two places for the two to drift.
 */
function useActivePoint() {
  const [active, setActive] = useState<number | null>(null);
  const frame = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (active === null) return;
    const dismiss = (event: PointerEvent) => {
      if (!frame.current?.contains(event.target as Node)) setActive(null);
    };
    document.addEventListener("pointerdown", dismiss);
    return () => document.removeEventListener("pointerdown", dismiss);
  }, [active]);

  return { active, setActive, frame };
}

/* ------------------------------------------------------------- area --- */

export type Point = { label: string; value: number; caption?: string };

/**
 * Change over time — the shape of the last year's takings.
 *
 * An area rather than bars because the question is the trend, not the exact
 * value of month seven; the one number worth reading precisely is called out
 * above the plot, and the rest is available on hover.
 */
export function AreaChart({
  points,
  format = money,
  height = 168,
}: {
  points: Point[];
  format?: (value: number) => string;
  height?: number;
}) {
  const { active, setActive, frame } = useActivePoint();

  const max = Math.max(...points.map((p) => p.value), 1);
  // A little headroom, so the tallest month doesn't touch the top edge.
  const ceiling = max * 1.15;
  const step = points.length > 1 ? 100 / (points.length - 1) : 0;
  const at = (index: number, value: number) =>
    `${index * step},${40 - (value / ceiling) * 40}`;

  const line = points.map((p, i) => at(i, p.value)).join(" ");
  const area = `0,40 ${line} 100,40`;
  const shown = active === null ? null : points[active];

  return (
    <figure className="m-0">
      <div className="relative" ref={frame}>
        <svg
          viewBox="0 0 100 40"
          preserveAspectRatio="none"
          style={{ height }}
          className="w-full"
          role="img"
          aria-label={`${points.length} points, highest ${format(max)}`}
        >
          <defs>
            <linearGradient id="soma-area" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="var(--color-signal)" stopOpacity="0.16" />
              <stop offset="100%" stopColor="var(--color-signal)" stopOpacity="0" />
            </linearGradient>
          </defs>
          {/* Recessive grid: three lines, no labels, no box. */}
          {[10, 20, 30].map((y) => (
            <line
              key={y}
              x1="0"
              y1={y}
              x2="100"
              y2={y}
              stroke="var(--color-divider)"
              strokeWidth="1"
              vectorEffect="non-scaling-stroke"
            />
          ))}
          <polygon points={area} fill="url(#soma-area)" />
          <polyline
            points={line}
            fill="none"
            stroke="var(--color-signal)"
            strokeWidth="2"
            strokeLinejoin="round"
            strokeLinecap="round"
            vectorEffect="non-scaling-stroke"
          />
          {active !== null && (
            <line
              x1={active * step}
              y1="0"
              x2={active * step}
              y2="40"
              stroke="var(--color-slate)"
              strokeWidth="1"
              vectorEffect="non-scaling-stroke"
            />
          )}
        </svg>

        {/* The hover dot is HTML, not SVG: a circle inside a stretched viewBox
            would be drawn as an ellipse. */}
        {active !== null && (
          <span
            aria-hidden="true"
            className="pointer-events-none absolute h-2.5 w-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-surface bg-signal"
            style={{
              left: `${active * step}%`,
              top: `${(1 - points[active].value / ceiling) * height}px`,
            }}
          />
        )}

        <HitRow
          count={points.length}
          onActive={setActive}
          label={(i) => `${points[i].label}: ${format(points[i].value)}`}
        />

        {shown && (
          <Tooltip
            at={points.length > 1 ? active! / (points.length - 1) : 0.5}
            title={shown.caption ?? shown.label}
            value={format(shown.value)}
          />
        )}
      </div>
      <Axis points={points} />
    </figure>
  );
}

/* ------------------------------------------------------------ columns --- */

/**
 * One bar per day. Bars rather than a line because a day is a discrete thing
 * that either happened or didn't, and fourteen of them read as counts.
 */
export function ColumnChart({
  points,
  format = (v: number) => String(v),
  height = 148,
}: {
  points: Point[];
  format?: (value: number) => string;
  height?: number;
}) {
  const { active, setActive, frame } = useActivePoint();
  const max = Math.max(...points.map((p) => p.value), 1);
  const shown = active === null ? null : points[active];

  return (
    <figure className="m-0">
      <div className="relative" ref={frame}>
        <div
          className="flex items-end gap-0.5"
          style={{ height }}
          role="img"
          aria-label={`${points.length} days, busiest ${format(max)}`}
        >
          {points.map((point, index) => (
            <span
              key={point.label}
              // The data wears the accent; hovering *dims the rest* rather than
              // lighting one up. A chart whose every bar is pale until touched
              // reads as disabled, and on a phone nothing is ever touched.
              className={`flex-1 rounded-t-[4px] transition-colors duration-150 ${
                active === null || active === index ? "bg-signal" : "bg-tint"
              }`}
              // A floor of 2px so an empty day is still a visible tick on the
              // baseline rather than a gap the eye reads as missing data.
              style={{
                height: `${Math.max((point.value / max) * 100, point.value > 0 ? 6 : 2)}%`,
              }}
            />
          ))}
        </div>
        <HitRow
          count={points.length}
          onActive={setActive}
          label={(i) => `${points[i].label}: ${format(points[i].value)}`}
        />
        {shown && (
          <Tooltip
            at={(active! + 0.5) / points.length}
            title={shown.caption ?? shown.label}
            value={format(shown.value)}
          />
        )}
      </div>
      <Axis points={points} />
    </figure>
  );
}

/* ----------------------------------------------------------- bar list --- */

export type BarRow = {
  label: string;
  /** A second line under the label — a variant's options, mostly. */
  note?: string;
  value: number;
  /** What to print at the right. Defaults to the value. */
  display?: string;
};

/**
 * Magnitude across a handful of named things — best sellers, the order mix.
 *
 * Deliberately a labelled bar list and not a pie or donut. A pie of seven order
 * statuses needs seven hues that stay distinct for a colourblind reader on a
 * phone in sunlight; a list needs one, puts every name in text, and can be read
 * by a screen reader in order. Sorted by size, so the answer is the first row.
 */
export function BarList({
  rows,
  empty,
}: {
  rows: BarRow[];
  empty: string;
}) {
  if (rows.length === 0) {
    return <p className="py-6 text-center text-small text-muted">{empty}</p>;
  }
  const max = Math.max(...rows.map((row) => row.value), 1);

  return (
    <ul className="flex flex-col gap-3.5">
      {rows.map((row) => (
        <li key={`${row.label}-${row.note ?? ""}`}>
          <div className="flex items-baseline justify-between gap-3">
            <span className="min-w-0 truncate text-small font-semibold text-ink">
              {row.label}
              {row.note && (
                <span className="font-medium text-muted"> · {row.note}</span>
              )}
            </span>
            <span className="flex-none text-small font-bold tabular-nums text-ink">
              {row.display ?? row.value}
            </span>
          </div>
          <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-softer">
            <div
              className="h-full rounded-full bg-signal"
              style={{ width: `${Math.max((row.value / max) * 100, 2)}%` }}
            />
          </div>
        </li>
      ))}
    </ul>
  );
}

/* ---------------------------------------------------------- internals --- */

/**
 * An invisible row of hit targets over a plot.
 *
 * Separate from the marks because a 2px line and a 4px-wide bar are impossible
 * to hit on a phone: the target is the whole column, full height, whatever the
 * mark inside it looks like.
 *
 * The pointer is read on the *row*, not on each column, so one set of handlers
 * covers all three input methods: a mouse hovering, a finger tapping, and a
 * thumb dragging across to scrub. `touch-action: pan-y` is what makes the last
 * one safe — a sideways drag scrubs the chart, a downward one still scrolls the
 * page, and the browser decides which is which rather than us guessing.
 */
function HitRow({
  count,
  onActive,
  label,
}: {
  count: number;
  onActive: (index: number | null) => void;
  label: (index: number) => string;
}) {
  const pick = useCallback(
    (event: React.PointerEvent<HTMLDivElement>) => {
      const { left, width } = event.currentTarget.getBoundingClientRect();
      if (width === 0) return;
      const ratio = (event.clientX - left) / width;
      onActive(Math.min(count - 1, Math.max(0, Math.floor(ratio * count))));
    },
    [count, onActive],
  );

  return (
    <div
      // The tap highlight is a grey flash the width of the whole column on
      // Android; the marker and the tooltip are the feedback here.
      className="absolute inset-0 flex touch-pan-y [-webkit-tap-highlight-color:transparent]"
      onPointerDown={pick}
      // Fires on hover for a mouse and only while held for a finger, which is
      // exactly the difference we want between the two.
      onPointerMove={pick}
      onPointerLeave={(event) => {
        if (event.pointerType === "mouse") onActive(null);
      }}
      // The browser took the gesture over to scroll the page; the reader is no
      // longer asking about a point.
      onPointerCancel={() => onActive(null)}
    >
      {Array.from({ length: count }, (_, index) => (
        <button
          key={index}
          type="button"
          tabIndex={-1}
          aria-label={label(index)}
          className="h-full flex-1 cursor-default focus:outline-none"
          onFocus={() => onActive(index)}
          onBlur={() => onActive(null)}
        />
      ))}
    </div>
  );
}

/**
 * @param at Where along the plot the point sits, 0 to 1.
 */
function Tooltip({
  at,
  title,
  value,
}: {
  at: number;
  title: string;
  value: string;
}) {
  // Centred on the point in the middle of the plot, anchored to the edge near
  // either end. Centring everywhere put half the first month's tooltip outside
  // the card, which on a phone is half of it outside the screen.
  const position: React.CSSProperties =
    at <= 0.12
      ? { left: 0 }
      : at >= 0.88
        ? { right: 0 }
        : { left: `${at * 100}%`, transform: "translateX(-50%)" };

  return (
    <div
      role="status"
      className="pointer-events-none absolute bottom-full z-10 mb-2 max-w-full whitespace-nowrap rounded-field border border-border bg-surface px-2.5 py-1.5 shadow-[0_8px_20px_rgba(10,10,10,0.10)]"
      style={position}
    >
      <span className="block text-micro font-semibold text-muted">{title}</span>
      <span className="block text-small font-bold tabular-nums text-ink">
        {value}
      </span>
    </div>
  );
}

/**
 * The x axis, as HTML text at its real size.
 *
 * Only the ends and the middle are labelled. Twelve month names across a phone
 * either overlap or rotate to 45°, and a reader who wants month seven can hover
 * it — the axis is here to say what range they are looking at.
 */
function Axis({ points }: { points: Point[] }) {
  if (points.length === 0) return null;
  const middle = Math.floor((points.length - 1) / 2);
  return (
    <figcaption className="mt-2.5 flex justify-between text-micro font-semibold text-muted">
      <span>{points[0].label}</span>
      {points.length > 2 && (
        <span className="hidden sm:inline">{points[middle].label}</span>
      )}
      <span>{points[points.length - 1].label}</span>
    </figcaption>
  );
}
