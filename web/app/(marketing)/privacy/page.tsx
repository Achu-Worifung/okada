import { DocPage } from "@/components/doc-page";
import { site } from "@/content/site";
import { pageMetadata } from "@/lib/seo";

export const metadata = pageMetadata({
  title: "Privacy Policy",
  description: `How ${site.name} handles personal data, and why the fleet — not us — is the controller.`,
  path: "/privacy",
});

/**
 * Interim privacy policy.
 *
 * The previous version was written for the consumer marketplace: it framed
 * OkadaDrop as the controller deciding how sender, rider and recipient data is
 * used. Under the pivot the fleet is the controller and Fleet OS is its
 * processor — a materially better position, but one that only holds if the
 * contract and this page say so. See docs/RISK_LEDGER.md (A1) and
 * docs/GO_LIVE.md §0: our own registration with Ghana's Data Protection
 * Commission is the single unresolved exposure, and it is with counsel.
 *
 * This is a short, honest statement of the arrangement until that work is done.
 * It deliberately does not claim the position is settled.
 */
export default function PrivacyPage() {
  return (
    <DocPage
      title="Privacy Policy"
      intro={`${site.name} is software that delivery fleets run. For the personal data that flows through it, the fleet decides what happens and we act on its instructions.`}
      updated="5 September 2026"
    >
      <aside className="not-prose mb-10 rounded-card border border-tint-border bg-tint p-5 text-small leading-[1.65] text-tint-ink">
        <strong className="font-extrabold">This is an interim policy.</strong> Our
        registration with Ghana&rsquo;s Data Protection Commission and the
        supporting data-processing terms are in progress. This page will be
        replaced with the full policy once that is complete; in the meantime it
        describes how the platform actually works.
      </aside>

      <h2>Who is responsible for what</h2>
      <p>
        For personal data about a fleet&rsquo;s riders, its customers and their
        recipients — names, phone numbers, addresses, delivery records, rider
        location during a job — the <strong>fleet is the data controller</strong>.
        It decides what is collected and why. {site.name} is a{" "}
        <strong>processor</strong>: we hold and move that data only to run the
        service the fleet has asked us to run.
      </p>
      <p>
        For data about the people we deal with directly — fleet operators,
        developer-account holders, and visitors to this website — {site.name} is
        the controller.
      </p>

      <h2>What the platform processes on a fleet&rsquo;s behalf</h2>
      <ul>
        <li>
          <strong>Delivery records</strong> — pickup and drop-off addresses,
          package details, fares and the timestamp of every status change.
        </li>
        <li>
          <strong>People on a delivery</strong> — the recipient&rsquo;s name and
          phone number, so the rider can reach them and a handover code can be
          sent; the rider&rsquo;s name and phone number.
        </li>
        <li>
          <strong>Rider location</strong> — a rider&rsquo;s device position while
          they are on an active delivery, so the fleet and the recipient can see
          the job move. Not collected when no delivery is running.
        </li>
        <li>
          <strong>Proof of delivery</strong> — a photo, a signature or a code the
          recipient reads out, attached to the job.
        </li>
      </ul>

      <h2>What we process as controller</h2>
      <ul>
        <li>
          <strong>Account details</strong> — the name, email and phone number of
          fleet staff and developer-account holders, to run their accounts and
          contact them.
        </li>
        <li>
          <strong>Usage and billing</strong> — what each fleet used, for support
          and invoicing.
        </li>
        <li>
          <strong>This website</strong> — standard server logs. No advertising
          trackers.
        </li>
      </ul>

      <h2>What we never do</h2>
      <p>
        We don&rsquo;t sell personal data, we don&rsquo;t use it for advertising,
        and we don&rsquo;t use a fleet&rsquo;s data for anything the fleet has not
        instructed. We don&rsquo;t track anyone&rsquo;s location outside an active
        delivery.
      </p>

      <h2>Who else processes it</h2>
      <p>
        We use sub-processors under contract to run the service: cloud hosting, a
        mapping and geocoding provider, and a Ghanaian SMS aggregator. Each
        receives only what it needs for its part. Payment providers are not in
        this list, because no customer payments run through the platform.
      </p>

      <h2>How long it is kept</h2>
      <p>
        Delivery records are retained for as long as the fleet&rsquo;s agreement
        and Ghanaian financial-record law require. Live location traces are
        short-lived and deleted within 90 days. When a fleet leaves, its data is
        returned or deleted on the terms in the agreement.
      </p>

      <h2>Your rights</h2>
      <p>
        If you are a rider or a recipient, the fleet is the controller of your
        data — contact the fleet to see, correct or delete it. If you contact{" "}
        {site.name} instead, we will pass the request to the right fleet. If you
        are a fleet operator or developer-account holder, mail{" "}
        <a href={`mailto:${site.contactEmail}`}>{site.contactEmail}</a> and we
        respond within 30 days. You can also complain to Ghana&rsquo;s Data
        Protection Commission.
      </p>

      <h2>Changes</h2>
      <p>
        When the full policy replaces this one, we will note the change here and
        tell fleet operators before it takes effect.
      </p>
    </DocPage>
  );
}
