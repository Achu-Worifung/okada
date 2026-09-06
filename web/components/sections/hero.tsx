import { ConsoleBoard, PhoneFrame, TrackingScreen } from "@/components/app-screens";
import { Icon } from "@/components/icons";
import Link from "next/link";
import { hero } from "@/content/site";

export function Hero() {
  return (
    <section
      id="top"
      className="on-field relative isolate overflow-hidden bg-field text-on-field"
    >
      <Backdrop />

      <div className="page relative grid items-center gap-x-16 gap-y-16 pt-28 pb-14 sm:pt-32 lg:grid-cols-[minmax(0,0.92fr)_minmax(0,1.04fr)] lg:pt-36 lg:pb-24">
        <div>
          <p className="reveal inline-flex items-center gap-2.5 rounded-full border border-field-line bg-field-raise px-3.5 py-1.5 text-micro font-bold tracking-[0.02em] text-on-field-secondary">
            <span className="relative flex h-2 w-2" aria-hidden="true">
              <span
                className="absolute inset-0 rounded-full bg-signal-bright"
                style={{ animation: "soma-pulse 2.4s var(--ease-out-quart) infinite" }}
              />
              <span className="relative h-full w-full rounded-full bg-signal-bright" />
            </span>
            {hero.status}
          </p>

          <h1 className="reveal mt-6 text-display" style={{ "--i": 1 } as React.CSSProperties}>
            {hero.headline[0]}
            <br />
            <span className="text-signal-bright">{hero.headline[1]}</span>
          </h1>

          <p
            className="reveal measure mt-7 text-lead text-on-field-secondary"
            style={{ "--i": 2 } as React.CSSProperties}
          >
            {hero.lead}
          </p>

          <div
            className="reveal mt-9 flex flex-wrap items-center gap-3"
            style={{ "--i": 3 } as React.CSSProperties}
          >
            {/* App-store badges went with the consumer product. A fleet owner
                does not download anything — they talk to somebody and get a
                console with their name on it. */}
            <Link
              href="/contact"
              className="inline-flex h-14 items-center rounded-[13px] bg-signal-bright px-6 text-body font-bold text-field transition-transform duration-200 hover:scale-[1.02] active:scale-[0.99]"
            >
              Book a walkthrough
            </Link>
            <a
              href="#features"
              className="group inline-flex h-14 items-center gap-2 rounded-[13px] border border-field-line-hi px-5 text-body font-bold text-on-field transition-colors duration-200 hover:border-signal-bright hover:text-signal-bright"
            >
              Learn more
              <Icon
                name="chevronDown"
                size={18}
                strokeWidth={2.4}
                className="transition-transform duration-300 ease-[var(--ease-out-quart)] group-hover:translate-y-0.5"
              />
            </a>
          </div>

          <ul
            className="reveal mt-9 flex flex-wrap gap-x-6 gap-y-2.5"
            style={{ "--i": 4 } as React.CSSProperties}
          >
            {hero.proof.map((item) => (
              <li
                key={item}
                className="flex items-center gap-2 text-small font-semibold text-on-field-muted"
              >
                <Icon
                  name="check"
                  size={15}
                  strokeWidth={3}
                  className="text-signal-bright"
                />
                {item}
              </li>
            ))}
          </ul>
        </div>

        <div
          className="reveal relative mx-auto w-full max-w-[440px] sm:max-w-[540px] lg:max-w-none lg:pr-4"
          style={{ "--i": 2 } as React.CSSProperties}
        >
          {/* The Signal Glow, scaled up. The one shadow the brand allows. */}
          <div
            className="pointer-events-none absolute -inset-16 -z-10 opacity-70"
            style={{
              background:
                "radial-gradient(closest-side, rgba(61,217,139,0.30), rgba(61,217,139,0) 72%)",
            }}
            aria-hidden="true"
          />
          {/* The board, because that is what a fleet is buying: their own
              riders on a screen and the queue their dispatcher works. */}
          <ConsoleBoard />
          {/* Secondary, on wide viewports: the tracking screen their
              customer opens — in the fleet's name, not ours. Sits over the
              map's bottom corner so the queue stays fully legible. */}
          <div className="pointer-events-none absolute -bottom-16 -left-6 hidden w-[140px] drop-shadow-xl lg:block xl:-left-10 xl:w-[154px]">
            <PhoneFrame
              priority
              label="A recipient's tracking screen carrying the fleet's name: the rider's marker moving along the route, the delivery In transit arriving 10:47, with Rider found and Picked up already complete."
            >
              <TrackingScreen />
            </PhoneFrame>
          </div>
        </div>
      </div>

      <StatusRail />
    </section>
  );
}

/**
 * The live status rail: the app's four real delivery states, with a pip that
 * runs the length of the track. This is the product's actual hero moment, so
 * it gets the page's signature motion. The labels never flicker — only the
 * progress line moves — so the rail stays readable while it animates.
 */
function StatusRail() {
  return (
    <div className="relative border-t border-field-line">
      {/* Track + travelling pip: md and up, where four columns fit honestly. */}
      <div className="pointer-events-none absolute inset-x-0 top-0 hidden md:block" aria-hidden="true">
        <div
          className="h-[2px] w-full origin-left bg-signal-bright"
          style={{
            animation: "soma-rail 9s var(--ease-out-quart) infinite alternate",
          }}
        />
        {/* The track is clipped and the pip stops a pip-width short, so the
            mark and its ring stay inside the rail at both ends. */}
        <div className="relative -mt-[10px] h-[18px] w-full overflow-hidden">
          <div
            className="relative h-full w-full"
            style={
              {
                "--pip-size": "18px",
                animation: "soma-pip-x 9s var(--ease-out-quart) infinite alternate",
              } as React.CSSProperties
            }
          >
            <span className="absolute left-[3px] top-[3px] block h-3 w-3 rounded-full bg-signal-bright ring-[3px] ring-signal-bright/25" />
          </div>
        </div>
      </div>

      <ol className="page grid grid-cols-2 gap-x-6 gap-y-7 py-8 md:grid-cols-4 md:py-9">
        {hero.rail.map((state, i) => (
          <li key={state.label} className="flex flex-col gap-1.5">
            <span className="flex items-center gap-2">
              <span
                className={`h-1.5 w-1.5 rounded-full ${i === 0 ? "bg-signal-bright" : "bg-field-line-hi"}`}
                aria-hidden="true"
              />
              <span className="text-micro font-bold tracking-[0.02em] text-on-field-muted">
                {state.detail}
              </span>
            </span>
            <span className="text-body font-bold tracking-[-0.015em] text-on-field">
              {state.label}
            </span>
          </li>
        ))}
      </ol>
    </div>
  );
}

/** Faint route traces in the field's own hue — texture, never a focal point. */
function Backdrop() {
  return (
    <div className="pointer-events-none absolute inset-0 -z-10 overflow-hidden" aria-hidden="true">
      <svg
        className="absolute -right-[10%] -top-[18%] h-[150%] w-[120%] text-field-line lg:-right-[22%] lg:w-[85%]"
        viewBox="0 0 600 700"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.5"
        preserveAspectRatio="xMidYMid slice"
      >
        <path d="M-40 620h180V400h190V190h150V-40" opacity=".55" />
        <path d="M-40 470h90V300h250V80h300" opacity=".4" />
        <path d="M60 740V520h230V320h180V60h190" opacity=".3" />
        <path d="M-40 250h140V70h220v-140" opacity=".25" />
      </svg>
      <div
        className="absolute inset-x-0 bottom-0 h-56"
        style={{
          background: "linear-gradient(to top, var(--color-field), transparent)",
        }}
      />
    </div>
  );
}
