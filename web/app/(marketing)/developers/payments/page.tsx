import { DocsShell } from "@/components/docs/docs-shell";
import { Callout } from "@/components/docs/primitives";
import { payments } from "@/content/developers";
import { pageMetadata } from "@/lib/seo";

export const metadata = pageMetadata({
  title: payments.title,
  description:
    "Who collects a fare on a Fleet OS delivery, and why none of it passes through us. Cash at the door, recorded but never moved.",
  path: "/developers/payments",
});

/**
 * This page used to document a prepaid Mobile Money flow and a
 * `/partner/payment-methods` endpoint. Both are gone: Slice 1 removed the
 * collection path outright, and `_resolve_billing` now refuses anything but
 * cash with an error saying so.
 *
 * It was rewritten rather than deleted because the question does not go away —
 * "how does this get paid for" is the second thing any shipper asks — and
 * because the honest answer is the pivot's whole argument. Taking a fare into
 * our own balance is what would make us the courier rather than the courier's
 * software.
 */
export default function PaymentsPage() {
  return (
    <DocsShell
      current="/developers/payments"
      title={payments.title}
      intro={payments.intro}
    >
      <h2>{payments.prepaid.heading}</h2>
      <p>{payments.prepaid.body}</p>
      <p>{payments.prepaid.consequence}</p>

      <Callout title="Cash is the default, and the only value">
        Riders collect at the door, which is how deliveries in Accra are
        overwhelmingly paid for. Booking with{" "}
        <code>payment_method: &quot;cash&quot;</code> is what records the amount
        against the job; an explicit <code>&quot;paystack&quot;</code> is
        refused with an error rather than silently downgraded, so nobody is left
        believing a fare was collected when none was.
      </Callout>

      <h2>{payments.registration.heading}</h2>
      <p>{payments.registration.body}</p>

      <ol className="not-prose">
        {payments.registration.steps.map((step, i) => (
          <li
            key={step}
            className="flex gap-4 border-b border-divider py-4 last:border-0"
          >
            <span
              aria-hidden="true"
              className="mt-0.5 grid h-7 w-7 flex-none place-items-center rounded-full bg-tint text-small font-extrabold text-tint-ink"
            >
              {i + 1}
            </span>
            <p className="min-w-0 text-small leading-[1.65] text-secondary">
              {step}
            </p>
          </li>
        ))}
      </ol>

      <h2>What follows from that</h2>
      {payments.rules.map((rule) => (
        <div key={rule.heading}>
          <h3>{rule.heading}</h3>
          <p>{rule.body}</p>
        </div>
      ))}
    </DocsShell>
  );
}
