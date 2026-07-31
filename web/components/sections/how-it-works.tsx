import { SectionHeading } from "@/components/section-heading";
import { howItWorks } from "@/content/site";

/**
 * How it works.
 *
 * The one place on the page where numbers are earned: this genuinely is an
 * ordered sequence, and the order is information the reader needs. The steps
 * sit on a route line with the green progress running along it — the same
 * material as the hero rail, so the two read as one system.
 */
export function HowItWorks() {
  return (
    <section id="how-it-works" className="section-y bg-soft">
      <div className="page">
        <SectionHeading heading={howItWorks.heading} lead={howItWorks.lead} />

        {/* Columns follow the number of steps, so adding or removing one in
            content/site.ts needs no change here. */}
        <ol
          className="mt-14 grid gap-9 lg:mt-16 lg:grid-cols-[repeat(var(--steps),minmax(0,1fr))] lg:gap-8"
          style={{ "--steps": howItWorks.steps.length } as React.CSSProperties}
        >
          {howItWorks.steps.map((step, i) => {
            const last = i === howItWorks.steps.length - 1;
            return (
              <li
                key={step.title}
                className="reveal relative flex gap-5 lg:flex-col lg:gap-0"
                style={{ "--i": i } as React.CSSProperties}
              >
                {/* Connector: chip edge to the next chip's edge, exactly. Runs
                    down the list until lg, across the row from lg — tablet
                    columns are too narrow for four readable measures. */}
                {!last && (
                  <>
                    <span
                      aria-hidden="true"
                      className="absolute left-[23px] top-12 -bottom-9 w-0.5 bg-border lg:left-12 lg:right-[-2rem] lg:top-[23px] lg:bottom-auto lg:h-0.5 lg:w-auto"
                    />
                    {/* Inherits --i from the <li> for its draw delay. */}
                    <span
                      aria-hidden="true"
                      className="step-fill absolute left-[23px] top-12 -bottom-9 w-0.5 bg-signal lg:left-12 lg:right-[-2rem] lg:top-[23px] lg:bottom-auto lg:h-0.5 lg:w-auto"
                    />
                  </>
                )}

                <span className="relative z-10 grid h-12 w-12 flex-none place-items-center rounded-full bg-signal text-lead font-extrabold text-white ring-4 ring-soft">
                  {i + 1}
                </span>
                <div className="lg:mt-6">
                  {/* Two-line floor keeps every body copy starting on the same
                      baseline when one title wraps and the others don't. */}
                  <h3 className="text-h3 text-ink lg:min-h-[2.36em]">{step.title}</h3>
                  <p className="mt-2 max-w-[34ch] text-body text-secondary">
                    {step.body}
                  </p>
                </div>
              </li>
            );
          })}
        </ol>
      </div>
    </section>
  );
}
