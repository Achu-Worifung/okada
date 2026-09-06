import { DocPage } from "@/components/doc-page";
import { site } from "@/content/site";
import { pageMetadata } from "@/lib/seo";

export const metadata = pageMetadata({
  title: "Terms of Service",
  description: `The terms on which a delivery fleet licenses ${site.name}.`,
  path: "/terms",
});

/**
 * Interim terms.
 *
 * The previous version of this page was the consumer marketplace's agreement —
 * senders, riders, prepaid fares through Paystack, refunds, a GHS 1,000
 * loss-and-damage cap. Every line of it asserted the posture the pivot exists
 * to remove: that we price the job, hold the money and stand behind the
 * delivery. See docs/RISK_LEDGER.md (A9) and docs/GO_LIVE.md §5.7.
 *
 * This is a short, honest summary of the actual arrangement until the full
 * fleet agreement is drafted and reviewed. It is deliberately not written as a
 * binding contract, and it says so.
 */
export default function TermsPage() {
  return (
    <DocPage
      title="Terms of Service"
      intro={`${site.name} is software licensed to delivery companies. This page summarises the arrangement; the binding terms are in the agreement each fleet signs.`}
      updated="5 September 2026"
    >
      <aside className="not-prose mb-10 rounded-card border border-tint-border bg-tint p-5 text-small leading-[1.65] text-tint-ink">
        <strong className="font-extrabold">This is an interim summary.</strong> The
        full commercial and legal terms are being finalised with counsel. Until
        they are published here, the agreement between {site.name} and a fleet is
        the signed order form and master terms provided during onboarding. Nothing
        on this page overrides that document or creates a contract on its own.
      </aside>

      <h2>What {site.name} is</h2>
      <p>
        {site.name} is dispatch, tracking and proof-of-delivery software. We
        license it to delivery companies (&ldquo;fleets&rdquo;) in Ghana. We are
        not a courier, a logistics company or a payment service, and we are not a
        party to any delivery booked on the platform.
      </p>
      <p>The fleet, not {site.name}:</p>
      <ul>
        <li>
          holds the courier licence and the insurance, and is the operator of
          record for every delivery;
        </li>
        <li>employs or contracts its riders, and is responsible for them;</li>
        <li>
          sets the price its customers pay and collects it directly — no customer
          money passes through {site.name} in either direction;
        </li>
        <li>
          decides what its customers and their recipients see: the tracking page
          and the messages carry the fleet&rsquo;s name, not ours.
        </li>
      </ul>

      <h2>What we provide</h2>
      <p>
        Access to the console, the rider app, the Partner API and the tracking
        pages, on the plan the fleet has chosen; the dispatch and messaging
        infrastructure behind them; and support during the hours published on the
        site. Availability targets, support response times and the consequences of
        an outage are set out in the fleet agreement.
      </p>

      <h2>Payment to us</h2>
      <p>
        Fleets pay {site.name} a subscription in Ghana cedis, VAT inclusive,
        invoiced by bank transfer. Prices, billing interval and overage charges
        are on the{" "}
        <a href="/pricing">pricing page</a> and confirmed in the agreement. This
        is the only money that moves between a fleet and {site.name}.
      </p>

      <h2>Acceptable use</h2>
      <p>
        The platform may not be used to arrange anything a fleet is not licensed
        and insured to carry, to move goods that are illegal or unsafe on a
        motorbike, or in any way that breaches Ghanaian law. We may suspend an
        account that does, and will say why.
      </p>

      <h2>Data protection</h2>
      <p>
        How personal data is handled — and the fact that the fleet is the
        controller and {site.name} acts as its processor — is covered in the{" "}
        <a href="/privacy">Privacy Policy</a>.
      </p>

      <h2>Governing law</h2>
      <p>
        These terms and the fleet agreement are governed by the laws of the
        Republic of Ghana, and disputes are subject to the jurisdiction of the
        courts of Ghana.
      </p>

      <h2>Contact</h2>
      <p>
        Questions about these terms or the fleet agreement:{" "}
        <a href={`mailto:${site.contactEmail}`}>{site.contactEmail}</a>.
      </p>
    </DocPage>
  );
}
