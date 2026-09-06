import { DocPage } from "@/components/doc-page";
import { site } from "@/content/site";
import { pageMetadata } from "@/lib/seo";

export const metadata = pageMetadata({
  title: "Contact",
  description: `Reach the ${site.name} team — support for fleets on the platform, design-partner slots, press and partnerships.`,
  path: "/contact",
});

export default function ContactPage() {
  return (
    <DocPage
      title="Contact"
      intro="Real people in Accra, on email. We build and run the software; your fleet runs the deliveries, so anything about a specific delivery is yours to see on your own board."
    >
      <h2 id="support">Support</h2>
      <p>
        If you run a fleet on {site.name}, raise a support question from inside
        your console — the fleet, plan and settings context comes with it, so
        nobody has to ask you which account you are. Urgent issues that stop
        dispatch are flagged as such and jump the queue.
      </p>
      <p>
        Otherwise:{" "}
        <a href={`mailto:${site.supportEmail}`}>{site.supportEmail}</a>. We answer
        within one working day, {site.supportHours}.
      </p>

      <h2 id="demo">See your own fleet on a board</h2>
      <p>
        Tell us how many riders you run and how jobs reach you today. We set up a
        console with your name on it and show you your own operation moving — it
        takes about a week from that call to your first real delivery.
      </p>
      <p>
        Two design-partner slots are open: free for 90 days in exchange for a
        weekly call and a reference we can name. Email{" "}
        <a href={`mailto:${site.contactEmail}`}>{site.contactEmail}</a>.
      </p>

      <h2>Business and press</h2>
      <p>
        Partnerships, integrations and press enquiries:{" "}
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
