import type { Metadata } from "next";
import { DocPage } from "@/components/doc-page";
import { site } from "@/content/site";

export const metadata: Metadata = {
  title: "Terms of Service",
  description: `The terms you agree to when you use ${site.name}.`,
  alternates: { canonical: "/terms" },
};

export default function TermsPage() {
  return (
    <DocPage
      title="Terms of Service"
      intro={`The agreement between you and ${site.name} when you send or carry a package.`}
      updated="9 August 2026"
    >
      <p>
        By using {site.name} you agree to these terms. They apply to senders and to
        riders, and some sections apply only to one or the other.
      </p>

      <h2>What OkadaDrop is</h2>
      <p>
        {site.name} is a platform that connects people who need a package moved
        with independent okada riders who move it. We are not a courier company and
        riders are not our employees. We price the job, hold the record, handle
        settlement and set the standards riders must meet.
      </p>

      <h2>Using OkadaDrop as a sender</h2>
      <ul>
        <li>
          You must be 18 or older and give accurate pickup and drop-off details.
        </li>
        <li>
          You are responsible for what you send. Cash, live animals, illegal goods,
          hazardous materials, and anything a bike cannot carry safely are not
          permitted.
        </li>
        <li>
          The fare shown before you confirm is the fare you pay. If you change the
          drop-off after a rider has accepted, the fare is recalculated.
        </li>
        <li>
          You can cancel free of charge until a rider accepts. After that a small
          cancellation fee may apply, and it is shown before you confirm the
          cancellation.
        </li>
      </ul>

      <h2>Riding for OkadaDrop</h2>
      <ul>
        <li>
          You must hold a valid licence, a registered and roadworthy motorbike, and
          pass Ghana Card verification before accepting any job.
        </li>
        <li>
          You are an independent contractor. You choose when to work and which jobs
          to accept.
        </li>
        <li>
          You must deliver to the person or place specified, and record each status
          change honestly and at the time it happens.
        </li>
        <li>
          Repeated cancellations, poor ratings, or dishonest status updates can end
          your access to the platform.
        </li>
      </ul>

      <h2>Payment</h2>
      <p>
        Deliveries are prepaid in the app by Mobile Money or card, through our
        payment partner Paystack. Riders do not handle cash, so there is nothing
        to settle at the door. Rider earnings are paid out on the schedule shown
        in the app, less the platform fee disclosed at the time the job is
        accepted.
      </p>
      <p>
        A fare is earned on completion but does not become withdrawable straight
        away. It clears after a short holding period, shown in the app, during
        which the sender can report a problem with the delivery. Riders see what
        is clearing and what is on hold on their earnings screen.
      </p>

      <h2>Loss and damage</h2>
      <p>
        Report a lost or damaged package from the delivery&rsquo;s record in the app
        within 48 hours. We investigate every report against the trip record.
        Compensation is limited to the declared value of the package up to GHS
        1,000 per delivery, unless the law provides otherwise. Pack things
        properly — items sent unpacked or badly packed are not covered.
      </p>
      <p>
        Filing a report freezes that delivery&rsquo;s fare while we review it. We
        then decide one of two things and tell both parties: the fare is released
        to the rider, or it is refunded to the sender through the method they paid
        with. A fare already withdrawn before a report is upheld is set against the
        rider&rsquo;s future earnings. Cash deliveries cannot be refunded through
        the app.
      </p>

      <h2>Availability</h2>
      <p>
        We aim to keep {site.name} running, but we do not guarantee uninterrupted
        service. Weather, network outages and rider availability all affect whether
        a delivery can be made at a given moment.
      </p>

      <h2>Ending your account</h2>
      <p>
        You can close your account at any time from the app. We can suspend an
        account that breaks these terms, and we&rsquo;ll tell you why.
      </p>

      <h2>Governing law</h2>
      <p>
        These terms are governed by the laws of the Republic of Ghana, and disputes
        are subject to the jurisdiction of the courts of Ghana.
      </p>

      <h2>Contact</h2>
      <p>
        Questions about these terms:{" "}
        <a href={`mailto:${site.contactEmail}`}>{site.contactEmail}</a>.
      </p>
    </DocPage>
  );
}
