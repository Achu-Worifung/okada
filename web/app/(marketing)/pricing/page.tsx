import { SiteFooter } from "@/components/site-footer";
import { SiteHeader } from "@/components/site-header";
import { SectionHeading } from "@/components/section-heading";
import { Icon } from "@/components/icons";
import Link from "next/link";
import { pricing, site } from "@/content/site";
import { pageMetadata } from "@/lib/seo";

export const metadata = pageMetadata({
  title: "Pricing",
  description: `${site.name} costs one number a month, in cedis, VAT inclusive. Four plans by fleet size, billed by bank transfer.`,
  path: "/pricing",
});

/**
 * What it costs, in the currency the customer earns in.
 *
 * The pivot doc quoted dollars. That is reversed here, and the reason is
 * commercial rather than cosmetic: a Ghanaian SME shown a dollar figure has to
 * do the FX themselves and then find out what their bank adds — which was the
 * single largest objection in the risk register (B4). One cedi number removes
 * it, and moves the FX risk onto us, which is a cost we take deliberately.
 *
 * Quoted VAT-inclusive for the same reason. Ghana's 2026 effective rate is 20%
 * once NHIL and GETFund are counted; a price that grows by a fifth at checkout
 * has been quoted twice.
 */
export default function PricingPage() {
  return (
    <>
      <SiteHeader overHero={false} />
      <main id="main" className="pt-20">
        <div className="page section-y">
          <SectionHeading heading={pricing.heading} lead={pricing.lead} />
          <p className="measure mt-4 text-body text-secondary">{pricing.note}</p>

          <div className="mt-12 grid gap-5 lg:grid-cols-2 xl:grid-cols-4">
            {pricing.plans.map((plan) => (
              <div
                key={plan.tier}
                className={`flex flex-col rounded-card border bg-surface p-6 ${
                  "featured" in plan && plan.featured
                    ? "border-signal shadow-[0_10px_28px_rgba(0,128,72,0.12)]"
                    : "border-border"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <h3 className="text-heading text-ink">{plan.name}</h3>
                  {"featured" in plan && plan.featured && (
                    <span className="rounded-full bg-tint px-2.5 py-0.5 text-micro font-bold text-tint-ink">
                      Most fleets
                    </span>
                  )}
                </div>
                <p className="mt-1 text-micro text-secondary">{plan.pitch}</p>

                <p className="mt-5 text-title font-extrabold text-ink">
                  {plan.price}
                  <span className="text-small font-bold text-muted"> /month</span>
                </p>
                <p className="text-micro text-muted">VAT included</p>

                <p className="mt-4 text-small font-bold text-ink">{plan.riders}</p>
                <p className="text-micro text-muted">{plan.seats}</p>

                <ul className="mt-5 flex flex-1 flex-col gap-2">
                  {plan.includes.map((line) => (
                    <li key={line} className="flex gap-2 text-small text-secondary">
                      <Icon
                        name="check"
                        size={16}
                        strokeWidth={2.4}
                        className="mt-0.5 flex-none text-signal"
                      />
                      {line}
                    </li>
                  ))}
                  {plan.excludes.map((line) => (
                    // Shown rather than omitted: what a plan does *not* do is
                    // what a fleet is actually deciding between, and finding
                    // out after signing is how a customer stops trusting the
                    // rest of the page.
                    <li key={line} className="flex gap-2 text-small text-muted">
                      <span
                        aria-hidden="true"
                        className="mt-2 h-px w-3 flex-none bg-border"
                      />
                      {line}
                    </li>
                  ))}
                </ul>

                <Link
                  href="/contact"
                  className="mt-6 inline-flex h-12 items-center justify-center rounded-button border border-border text-small font-bold text-ink transition-colors hover:bg-soft"
                >
                  Talk to us
                </Link>
              </div>
            ))}
          </div>

          <div className="mt-12 rounded-card border border-border bg-soft p-6">
            <h2 className="text-heading text-ink">The small print, up front</h2>
            <ul className="mt-4 flex flex-col gap-3">
              {pricing.smallprint.map((line) => (
                <li key={line} className="measure text-small text-secondary">
                  {line}
                </li>
              ))}
            </ul>
          </div>
        </div>
      </main>
      <SiteFooter />
    </>
  );
}
