import type { Metadata } from "next";
import { DocPage } from "@/components/doc-page";
import { site } from "@/content/site";

export const metadata: Metadata = {
  title: "Contact",
  description: `Reach the ${site.name} team — support, riders, press and partnerships.`,
  alternates: { canonical: "/contact" },
};

export default function ContactPage() {
  return (
    <DocPage
      title="Contact"
      intro="Real people in Accra, on email. Support questions about a specific delivery are fastest from inside the app, where the trip record is already attached."
    >
      <h2 id="support">Support</h2>
      <p>
        For a problem with a delivery, open the app, find the delivery under{" "}
        <strong>Activity</strong> and tap <strong>Get help</strong>. That way the
        trip, rider and payment record come with your message and nobody has to ask
        you for a reference number.
      </p>
      <p>
        Otherwise:{" "}
        <a href={`mailto:${site.supportEmail}`}>{site.supportEmail}</a>. We answer
        within one working day.
      </p>

      <h2 id="riders">Ride with OkadaDrop</h2>
      <p>
        You&rsquo;ll need a working motorbike, a valid licence, your Ghana Card and
        a smartphone. Download the app, choose <strong>I want to deliver</strong>{" "}
        during sign-up, and upload your documents — verification usually takes a
        day or two.
      </p>
      <p>
        Questions before you sign up:{" "}
        <a href={`mailto:${site.contactEmail}`}>{site.contactEmail}</a>.
      </p>

      <h2>Business and press</h2>
      <p>
        Partnerships, bulk delivery accounts and press enquiries:{" "}
        <a href={`mailto:${site.contactEmail}`}>{site.contactEmail}</a>.
      </p>

      <h2>Where we are</h2>
      <p>
        {site.address}
        <br />
        <a href={`tel:${site.phone.replace(/\s/g, "")}`}>{site.phone}</a>
      </p>
    </DocPage>
  );
}
