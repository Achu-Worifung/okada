import type { Metadata } from "next";
import { DocPage } from "@/components/doc-page";
import { site } from "@/content/site";

export const metadata: Metadata = {
  title: "Privacy Policy",
  description: `How ${site.name} collects, uses and protects your personal data.`,
  alternates: { canonical: "/privacy" },
};

export default function PrivacyPage() {
  return (
    <DocPage
      title="Privacy Policy"
      intro={`What ${site.name} collects, why we need it, and what we never do with it.`}
      updated="30 July 2026"
    >
      <p>
        This policy covers the {site.name} mobile apps and this website. It is
        written to be read, not to be survived. If anything here is unclear, mail{" "}
        <a href={`mailto:${site.contactEmail}`}>{site.contactEmail}</a> and
        we&rsquo;ll explain it plainly.
      </p>

      <h2>What we collect</h2>
      <ul>
        <li>
          <strong>Account details</strong> — your name, phone number and email, so
          riders and recipients can be matched with the right delivery.
        </li>
        <li>
          <strong>Delivery details</strong> — pickup and drop-off addresses,
          package size, fare and the timestamps of each status change. This is the
          record of the job.
        </li>
        <li>
          <strong>Location</strong> — the rider&rsquo;s device location while a
          delivery is active, so the sender can track it. Sender location is used
          only to suggest a pickup point, and only while the app is open.
        </li>
        <li>
          <strong>Payment references</strong> — the Mobile Money transaction
          reference for a delivery. We never see or store your full MoMo PIN or
          card details; those stay with the payment provider.
        </li>
        <li>
          <strong>Rider verification</strong> — Ghana Card, licence and plate
          details for people who sign up to deliver.
        </li>
      </ul>

      <h2>What we use it for</h2>
      <ul>
        <li>Matching a delivery with a nearby rider and pricing it by distance.</li>
        <li>Showing live status and position to the sender during a delivery.</li>
        <li>Settling payment and producing your receipt.</li>
        <li>Investigating a specific delivery when something goes wrong.</li>
        <li>Keeping the service safe — fraud, abuse and rider verification.</li>
      </ul>

      <h2>What we don&rsquo;t do</h2>
      <p>
        We don&rsquo;t sell your personal data. We don&rsquo;t share your contact
        details with advertisers. We don&rsquo;t track your location when no
        delivery is running.
      </p>

      <h2>Who else sees it</h2>
      <p>
        A rider on an active delivery sees the pickup and drop-off address, the
        recipient&rsquo;s first name and a masked phone number for that job only.
        Payment providers receive what they need to move the money. Our hosting and
        mapping providers process data on our behalf under contract. Nobody else
        gets it unless the law requires it.
      </p>

      <h2>How long we keep it</h2>
      <p>
        Delivery records are kept for seven years, because they are financial
        records. Live location traces are kept for 90 days and then deleted. If you
        close your account, we delete or anonymise everything we are not legally
        required to keep.
      </p>

      <h2>Your rights</h2>
      <p>
        You can ask for a copy of your data, ask us to correct it, or ask us to
        delete your account. Mail{" "}
        <a href={`mailto:${site.contactEmail}`}>{site.contactEmail}</a> and
        we&rsquo;ll respond within 30 days. You can also complain to Ghana&rsquo;s
        Data Protection Commission.
      </p>

      <h2>Changes</h2>
      <p>
        If we change this policy in a way that affects you, we&rsquo;ll say so in
        the app before the change takes effect.
      </p>
    </DocPage>
  );
}
