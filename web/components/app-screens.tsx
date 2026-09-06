import { Icon } from "@/components/icons";

/* ==========================================================================
   Rendered product screens — the console board and a recipient's tracking view

   These are the real Fleet OS surfaces rebuilt in markup, using the tokens from
   DESIGN.md, rather than exported bitmaps. Reasons: they stay sharp on any
   display, cost ~0 KB, can't 404, and re-theme with the tokens.

   The board (ConsoleBoard) is what a fleet buys; the phone (PhoneFrame +
   TrackingScreen) is what their customer sees — a tracking page in the fleet's
   name, not ours.

   TO SWAP IN REAL SCREENSHOTS LATER: drop PNGs into public/screens/ and
   replace the component body with
     () => <Image src="/screens/board.png" alt="…" fill sizes="560px" />
   Nothing else in the site needs to change.
   ========================================================================== */

export function PhoneFrame({
  children,
  label,
  className = "",
  priority = false,
}: {
  children: React.ReactNode;
  /**
   * What the screen shows, for assistive tech. The rendered UI is treated as
   * one image with alt text — same as a real screenshot would be — so its
   * internals don't leak into the page's heading outline or tab order.
   */
  label: string;
  className?: string;
  /** The hero phone gets the Signal Glow; carousel phones stay flat. */
  priority?: boolean;
}) {
  return (
    <div
      className={`relative aspect-[9/19.5] w-full bg-ink p-[2.4%] ${
        priority
          ? "shadow-[0_30px_70px_-20px_rgba(0,0,0,0.55),0_0_90px_-30px_rgba(61,217,139,0.5)]"
          : "shadow-[0_18px_40px_-22px_rgba(10,10,10,0.45)]"
      } ${className}`}
      style={{ borderRadius: "12.5% / 5.8%" }}
    >
      <div
        className="phone-viewport relative h-full w-full overflow-hidden bg-surface"
        style={{ borderRadius: "10.5% / 4.9%" }}
      >
        <div className="phone-screen flex flex-col" role="img" aria-label={label}>
          <StatusBar />
          <div className="relative flex min-h-0 flex-1 flex-col">{children}</div>
          <GestureBar />
        </div>
      </div>
    </div>
  );
}

function StatusBar() {
  return (
    <div className="flex flex-none items-center justify-between px-[1.35em] pt-[0.75em] pb-[0.35em] text-[0.72em] font-bold text-ink">
      <span>10:24</span>
      <span className="flex items-center gap-[0.4em]" aria-hidden="true">
        {/* signal */}
        <svg viewBox="0 0 18 12" className="h-[0.85em] w-auto" fill="currentColor">
          <rect x="0" y="8" width="3" height="4" rx="1" />
          <rect x="5" y="5.5" width="3" height="6.5" rx="1" />
          <rect x="10" y="3" width="3" height="9" rx="1" />
          <rect x="15" y="0" width="3" height="12" rx="1" opacity=".3" />
        </svg>
        {/* wifi */}
        <svg viewBox="0 0 16 12" className="h-[0.8em] w-auto" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round">
          <path d="M1.4 4.2a9.5 9.5 0 0 1 13.2 0" />
          <path d="M4 7a6 6 0 0 1 8 0" />
          <path d="M6.6 9.7a2.4 2.4 0 0 1 2.8 0" />
        </svg>
        {/* battery */}
        <svg viewBox="0 0 26 12" className="h-[0.8em] w-auto">
          <rect x="0.6" y="0.6" width="21" height="10.8" rx="3" fill="none" stroke="currentColor" strokeWidth="1.2" opacity=".45" />
          <rect x="2.4" y="2.4" width="15" height="7.2" rx="1.8" fill="currentColor" />
          <path d="M23.4 4.2v3.6a2.2 2.2 0 0 0 0-3.6Z" fill="currentColor" opacity=".45" />
        </svg>
      </span>
    </div>
  );
}

function GestureBar() {
  return (
    <div className="flex flex-none justify-center pt-[0.5em] pb-[0.55em]" aria-hidden="true">
      <span className="h-[0.28em] w-[7.5em] rounded-full bg-ink/25" />
    </div>
  );
}

/* --------------------------------------------------------------------------
   Illustrated map

   Painted from the map tokens (DESIGN.md §2 Tertiary). Three marks, three
   shapes: origin is an ink ring with a surface core, destination is an ink pin
   planted at its tip, the rider is the green pip — the only mark that moves
   and the only one that is ever green.
   -------------------------------------------------------------------------- */

const ROUTE = "M56 248 L56 184 L122 184 L122 120 L256 120 L256 62";
const COLS: [number, number][] = [[6, 44], [62, 54], [128, 58], [198, 52], [262, 52]];
const ROWS: [number, number][] = [[6, 50], [68, 46], [126, 52], [190, 52], [254, 60]];
const PARKS = new Set(["1-2", "3-4", "0-0"]);

export function AppMap({
  rider = false,
  className = "",
}: {
  /** Show the moving rider pip — only true while a delivery is in transit. */
  rider?: boolean;
  className?: string;
}) {
  return (
    <svg
      viewBox="0 0 320 320"
      className={`h-full w-full ${className}`}
      preserveAspectRatio="xMidYMid slice"
      aria-hidden="true"
    >
      <rect width="320" height="320" fill="var(--color-map-base)" />

      {COLS.map(([x, w], ci) =>
        ROWS.map(([y, h], ri) => (
          <rect
            key={`${ci}-${ri}`}
            x={x}
            y={y}
            width={w}
            height={h}
            rx="3.5"
            fill={
              PARKS.has(`${ci}-${ri}`)
                ? "var(--color-map-park)"
                : "var(--color-map-block)"
            }
          />
        ))
      )}

      {/* Roads carry the map's structure, so they sit above the blocks. */}
      <g stroke="var(--color-map-road)" strokeLinecap="round" fill="none">
        <g strokeWidth="9">
          <path d="M0 184h320M0 248h320M56 0v320M256 0v320" />
        </g>
        <g strokeWidth="5.5" opacity=".85">
          <path d="M0 62h320M0 120h320M122 0v320M192 0v320" />
        </g>
      </g>

      {/* Route: a soft halo under the live line so it reads on any block. */}
      <path d={ROUTE} stroke="var(--color-surface)" strokeWidth="11" fill="none" strokeLinecap="round" strokeLinejoin="round" opacity=".9" />
      <path d={ROUTE} stroke="var(--color-signal)" strokeWidth="5.5" fill="none" strokeLinecap="round" strokeLinejoin="round" />

      {/* Destination: ink pin, planted at its tip. */}
      <g transform="translate(256 62)">
        <path
          d="M0 0c-5.4-7.3-7.5-10-7.5-13.1a7.5 7.5 0 1 1 15 0C7.5-10 5.4-7.3 0 0Z"
          fill="var(--color-ink)"
        />
        <circle cy="-13.1" r="2.7" fill="var(--color-surface)" />
      </g>

      {/* Origin: ink ring, surface core. */}
      <circle cx="56" cy="248" r="6.5" fill="var(--color-surface)" stroke="var(--color-ink)" strokeWidth="3.4" />

      {rider && (
        <g
          className="pip-travel"
          style={{
            offsetPath: `path("${ROUTE}")`,
            offsetRotate: "0deg",
            animation: "soma-travel 9s var(--ease-out-quart) infinite alternate",
          }}
        >
          <circle r="13" fill="var(--color-signal)" opacity=".18" />
          <circle r="7.5" fill="var(--color-signal)" stroke="var(--color-surface)" strokeWidth="3" />
        </g>
      )}
    </svg>
  );
}

/* --------------------------------------------------------------------------
   Shared screen parts
   -------------------------------------------------------------------------- */

function Sheet({ children, className = "" }: { children: React.ReactNode; className?: string }) {
  return (
    <div
      className={`relative -mt-[1.6em] flex min-h-0 flex-1 flex-col bg-surface px-[1.25em] pt-[0.7em] ${className}`}
      style={{ borderTopLeftRadius: "1.85em", borderTopRightRadius: "1.85em" }}
    >
      <span className="mx-auto mb-[0.85em] h-[0.28em] w-[2.6em] flex-none rounded-full bg-border" aria-hidden="true" />
      {children}
    </div>
  );
}

/* --------------------------------------------------------------------------
   1 · Home — "Where to?"
   -------------------------------------------------------------------------- */

const TRACK_STEPS = [
  { label: "Rider found", note: "Yaw accepted · 10:19", state: "done" },
  { label: "Picked up", note: "Osu, Oxford Street · 10:24", state: "done" },
  { label: "In transit", note: "3.1 km to go", state: "active" },
  { label: "Delivered", note: "Handover to Naa Adjeley", state: "next" },
] as const;

export function TrackingScreen() {
  return (
    <>
      <div className="relative h-[46%] flex-none overflow-hidden">
        <AppMap rider />
        {/* The one floating map control, matching the app's 48×48 object. */}
        <span className="absolute right-[1em] top-[1em] grid h-[2.6em] w-[2.6em] place-items-center rounded-[0.65em] border-[0.08em] border-border bg-surface text-slate shadow-[0_0.3em_0.8em_rgba(10,10,10,0.1)]">
          <Icon name="pin" size="1.2em" strokeWidth={2} />
        </span>
      </div>

      <Sheet>
        <div className="flex items-center justify-between">
          <span className="inline-flex items-center gap-[0.45em] rounded-full bg-tint px-[0.7em] py-[0.32em]">
            <span className="relative flex h-[0.5em] w-[0.5em]">
              <span
                className="absolute inset-0 rounded-full bg-signal"
                style={{ animation: "soma-pulse 2s var(--ease-out-quart) infinite" }}
              />
              <span className="relative h-full w-full rounded-full bg-signal" />
            </span>
            <span className="text-[0.72em] font-bold text-tint-ink">IN TRANSIT</span>
          </span>
          <span className="ps-cap font-semibold">Arrives 10:47</span>
        </div>

        <ol className="mt-[0.9em] flex flex-col gap-[0.3em]">
          {TRACK_STEPS.map((s) => {
            const active = s.state === "active";
            const done = s.state === "done";
            return (
              <li
                key={s.label}
                className={`flex items-center gap-[0.65em] rounded-[0.85em] px-[0.6em] py-[0.42em] ${active ? "bg-tint" : ""}`}
              >
                <span
                  className={`grid h-[1.55em] w-[1.55em] flex-none place-items-center rounded-full ${
                    done
                      ? "bg-signal text-white"
                      : active
                        ? "bg-signal text-white"
                        : "bg-soft text-muted"
                  }`}
                >
                  {done ? (
                    <Icon name="check" size="0.85em" strokeWidth={3} />
                  ) : active ? (
                    <Icon name="bike" size="0.95em" strokeWidth={2.2} />
                  ) : (
                    <span className="h-[0.35em] w-[0.35em] rounded-full bg-current" />
                  )}
                </span>
                <span className="min-w-0 flex-1">
                  <span
                    className={`block text-[0.85em] font-bold ${active ? "text-tint-ink" : done ? "text-ink" : "text-muted"}`}
                  >
                    {s.label}
                  </span>
                  <span
                    className={`block text-[0.7em] ${active ? "text-tint-ink/85" : "text-muted"}`}
                  >
                    {s.note}
                  </span>
                </span>
              </li>
            );
          })}
        </ol>

        <div className="mt-auto pb-[1em]">
          <div className="ps-card flex items-center gap-[0.7em] px-[0.8em] py-[0.7em]">
            <span className="grid h-[2.6em] w-[2.6em] flex-none place-items-center rounded-full bg-tint text-[0.9em] font-extrabold text-tint-ink">
              YO
            </span>
            <span className="min-w-0 flex-1">
              <span className="ps-label block">Yaw Ofori</span>
              <span className="ps-cap block">GR 4821-22 · ★ 4.9</span>
            </span>
            <span className="grid h-[2.3em] w-[2.3em] flex-none place-items-center rounded-full bg-signal text-white">
              <Icon name="phone" size="1.05em" strokeWidth={2} />
            </span>
          </div>
        </div>
      </Sheet>
    </>
  );
}

/* --------------------------------------------------------------------------
   The console board

   What a dispatcher works: riders as dots on the city, the queue of jobs with
   no rider yet, and the exceptions at the top. Painted from the same map and
   surface tokens as everything else. This mirrors components/console/board —
   keep the shape honest even though the data is frozen.
   -------------------------------------------------------------------------- */

const BOARD_RIDERS: { x: number; y: number; busy?: boolean }[] = [
  { x: 22, y: 30 },
  { x: 74, y: 22, busy: true },
  { x: 58, y: 52 },
  { x: 38, y: 70, busy: true },
  { x: 86, y: 62 },
  { x: 15, y: 55 },
];
const BOARD_JOBS: { x: number; y: number }[] = [
  { x: 64, y: 38 },
  { x: 30, y: 46 },
];

const BOARD_QUEUE = [
  { drop: "Madina Market, Stall 44", meta: "Kofi A. · 2 min ago" },
  { drop: "Ridge Clinic, pharmacy desk", meta: "Ama O. · 5 min ago" },
  { drop: "East Legon, 3rd Norla St", meta: "Yaw B. · 8 min ago" },
] as const;

export function ConsoleBoard({ className = "" }: { className?: string }) {
  return (
    <div
      role="img"
      aria-label="A fleet's dispatch board: 24 riders online with 6 free, 3 jobs waiting for a rider, riders shown as dots moving across a map of the city, and a queue of waiting deliveries each with an Assign button."
      className={`overflow-hidden rounded-[14px] border border-border bg-surface shadow-[0_30px_70px_-24px_rgba(10,10,10,0.5)] ${className}`}
    >
      {/* Browser chrome — the console is a web app on the fleet's own subdomain. */}
      <div className="flex items-center gap-2 border-b border-border bg-soft px-3.5 py-2.5">
        <span className="flex gap-1.5" aria-hidden="true">
          <span className="h-2.5 w-2.5 rounded-full bg-border" />
          <span className="h-2.5 w-2.5 rounded-full bg-border" />
          <span className="h-2.5 w-2.5 rounded-full bg-border" />
        </span>
        <span className="ml-1.5 truncate rounded-md bg-surface px-2.5 py-1 text-[11px] font-semibold text-muted">
          acme-couriers.fleet.app/board
        </span>
      </div>

      {/* Exceptions strip + stat row. */}
      <div className="grid grid-cols-3 gap-px bg-border">
        {[
          { label: "Riders online", value: "24", tone: "text-ink" },
          { label: "Free right now", value: "6", tone: "text-signal" },
          { label: "Waiting for a rider", value: "3", tone: "text-[#b23c17]" },
        ].map((s) => (
          <div key={s.label} className="bg-surface px-3.5 py-3">
            <p className={`text-[1.4rem] font-extrabold leading-none tabular-nums ${s.tone}`}>
              {s.value}
            </p>
            <p className="mt-1 text-[11px] font-semibold text-muted">{s.label}</p>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-[1.45fr_1fr]">
        {/* The city, with riders and pickups on it. */}
        <div className="relative border-r border-border">
          <BoardMap />
          <span className="absolute left-2.5 top-2.5 inline-flex items-center gap-1.5 rounded-full bg-surface/95 px-2 py-1 text-[10px] font-bold text-tint-ink shadow-sm">
            <span
              className="h-1.5 w-1.5 rounded-full bg-signal"
              style={{ animation: "soma-pulse 2s var(--ease-out-quart) infinite" }}
              aria-hidden="true"
            />
            LIVE
          </span>
        </div>

        {/* The queue. */}
        <div className="flex flex-col">
          <p className="border-b border-border px-3 py-2 text-[10px] font-extrabold uppercase tracking-[0.08em] text-muted">
            Waiting · 3
          </p>
          <ul className="flex flex-col divide-y divide-border">
            {BOARD_QUEUE.map((job) => (
              <li key={job.drop} className="px-3 py-2.5">
                <p className="truncate text-[12px] font-bold text-ink">{job.drop}</p>
                <p className="mt-0.5 truncate text-[10px] text-muted">{job.meta}</p>
                <span className="mt-1.5 inline-flex h-6 items-center rounded-md bg-signal px-2 text-[10px] font-bold text-white">
                  Assign
                </span>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </div>
  );
}

/**
 * The board's map: the same street grid as AppMap, but carrying a scatter of
 * riders and pickups rather than one route. Riders are green pips; a busy
 * rider carries a faint ring. Pickups are ink pins.
 */
function BoardMap() {
  return (
    <svg
      viewBox="0 0 320 240"
      className="h-full w-full"
      preserveAspectRatio="xMidYMid slice"
      aria-hidden="true"
    >
      <rect width="320" height="240" fill="var(--color-map-base)" />

      {COLS.map(([x, w], ci) =>
        ROWS.map(([y, h], ri) => (
          <rect
            key={`${ci}-${ri}`}
            x={x}
            y={y}
            width={w}
            height={h}
            rx="3.5"
            fill={
              PARKS.has(`${ci}-${ri}`)
                ? "var(--color-map-park)"
                : "var(--color-map-block)"
            }
          />
        ))
      )}

      <g stroke="var(--color-map-road)" strokeLinecap="round" fill="none">
        <g strokeWidth="9">
          <path d="M0 120h320M0 184h320M56 0v240M256 0v240" />
        </g>
        <g strokeWidth="5.5" opacity=".85">
          <path d="M0 62h320M122 0v240M192 0v240" />
        </g>
      </g>

      {BOARD_JOBS.map((job) => (
        <g key={`${job.x}-${job.y}`} transform={`translate(${(job.x / 100) * 320} ${(job.y / 100) * 240})`}>
          <path
            d="M0 0c-5.4-7.3-7.5-10-7.5-13.1a7.5 7.5 0 1 1 15 0C7.5-10 5.4-7.3 0 0Z"
            fill="var(--color-ink)"
          />
          <circle cy="-13.1" r="2.7" fill="var(--color-surface)" />
        </g>
      ))}

      {BOARD_RIDERS.map((rider) => (
        <g key={`${rider.x}-${rider.y}`} transform={`translate(${(rider.x / 100) * 320} ${(rider.y / 100) * 240})`}>
          {rider.busy && <circle r="12" fill="var(--color-signal)" opacity=".16" />}
          <circle
            r="6.5"
            fill="var(--color-signal)"
            stroke="var(--color-surface)"
            strokeWidth="2.75"
          />
        </g>
      ))}
    </svg>
  );
}
