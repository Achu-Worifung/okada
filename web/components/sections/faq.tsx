import { Icon } from "@/components/icons";
import { SectionHeading } from "@/components/section-heading";
import { faq } from "@/content/site";

/**
 * FAQ.
 *
 * Native <details>/<summary>: keyboard, screen-reader and browser find-in-page
 * all work with no JavaScript at all, and the answers are in the HTML for
 * crawlers. The open animation runs off `details[open]`, which is safe because
 * the panel only enters the render tree at that moment.
 */
export function Faq() {
  return (
    <section id="faq" className="section-y bg-soft">
      <div className="page grid gap-x-16 gap-y-10 lg:grid-cols-[minmax(0,0.8fr)_minmax(0,1.2fr)]">
        <SectionHeading heading={faq.heading} lead={faq.lead} className="lg:sticky lg:top-28 lg:self-start" />

        <div className="border-t border-border">
          {faq.items.map((item, i) => (
            <details
              key={item.q}
              name="soma-faq"
              className="faq-item reveal group border-b border-border"
              style={{ "--i": Math.min(i, 5) } as React.CSSProperties}
            >
              <summary className="flex items-start justify-between gap-6 py-6 text-left">
                <h3 className="text-lead font-extrabold tracking-[-0.02em] text-ink transition-colors duration-200 group-hover:text-signal">
                  {item.q}
                </h3>
                <span className="mt-0.5 grid h-7 w-7 flex-none place-items-center rounded-full bg-surface text-slate">
                  <Icon
                    name="chevronDown"
                    size={16}
                    strokeWidth={2.4}
                    className="faq-chevron transition-transform duration-300 ease-[var(--ease-out-quart)]"
                  />
                </span>
              </summary>
              <div className="faq-body pb-7 pr-12">
                <p className="measure text-body text-secondary">{item.a}</p>
              </div>
            </details>
          ))}
        </div>
      </div>
    </section>
  );
}
