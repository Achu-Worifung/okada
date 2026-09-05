import { Icon } from "@/components/icons";

/* ==========================================================================
   Phone frame + rendered app screens

   These are the real OkadaDrop UI rebuilt in markup, using the tokens from
   DESIGN.md, rather than exported bitmaps. Reasons: they stay sharp on any
   display, cost ~0 KB, can't 404, and re-theme with the tokens.

   TO SWAP IN REAL SCREENSHOTS LATER: drop PNGs into public/screens/ and
   replace the entry in `appScreens` below with
     () => <Image src="/screens/home.png" alt="…" fill sizes="320px" />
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
   5 · Delivered
   -------------------------------------------------------------------------- */
