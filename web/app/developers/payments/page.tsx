import type { Metadata } from "next";
import { CodeBlock } from "@/components/docs/code-block";
import { CodeTabs } from "@/components/docs/code-tabs";
import { DocsShell } from "@/components/docs/docs-shell";
import { Callout, RefTable } from "@/components/docs/primitives";
import { Icon } from "@/components/icons";
import { developers, payments } from "@/content/developers";

export const metadata: Metadata = {
  title: "Paying for deliveries",
  description:
    "How an OkadaDrop partner delivery is paid for: cash collected by the rider, or a debit from a Mobile Money account you register on your account.",
  alternates: { canonical: "/developers/payments" },
};

const REGISTER = `curl -X POST ${developers.apiBase}/partner/payment-methods \\
  -H "Authorization: Bearer $SOMA_API_KEY" \\
  -H "Content-Type: application/json" \\
  -d '{
    "provider": "mtn",
    "phone": "+233241112222",
    "account_name": "Acme Shop Ltd"
  }'`;

const REGISTER_JS = `const method = await fetch(
  "${developers.apiBase}/partner/payment-methods",
  {
    method: "POST",
    headers: {
      Authorization: \`Bearer \${process.env.SOMA_API_KEY}\`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      provider: "mtn",
      phone: "+233241112222",
      account_name: "Acme Shop Ltd",
    }),
  },
).then((r) => r.json());`;

const REGISTER_PY = `import os
import requests

method = requests.post(
    "${developers.apiBase}/partner/payment-methods",
    headers={"Authorization": f"Bearer {os.environ['SOMA_API_KEY']}"},
    json={
        "provider": "mtn",
        "phone": "+233241112222",
        "account_name": "Acme Shop Ltd",
    },
).json()`;

const REGISTER_RESPONSE = `{
  "id": "3d9a71b4-...",
  "provider": "mtn",
  "phone": "+233241112222",
  "account_name": "Acme Shop Ltd",
  "is_default": true,
  "created_at": "2026-08-01T09:12:44Z"
}`;

const BOOK_MOMO = `{
  "pickup_address": "Osu, Accra",
  "pickup_lat": 5.5560, "pickup_lng": -0.1820,
  "dropoff_address": "East Legon, Accra",
  "dropoff_lat": 5.6360, "dropoff_lng": -0.1530,
  "package_size": "small",
  "recipient_name": "Ama",
  "recipient_phone": "+233209876543",

  "payment_method": "paystack"
  // No payment_method_id — your default account is debited.
  // Name one with "payment_method_id" if you keep several.
}`;

const BAD_ACCOUNT = `{
  "error": {
    "code": "bad_request",
    "message": "That number is not a MTN Mobile Money account. Check the number and the network it belongs to.",
    "details": {}
  }
}`;

const NO_METHOD = `{
  "error": {
    "code": "bad_request",
    "message": "No Mobile Money account is registered on this partner account. Add one with POST /partner/payment-methods, name one with payment_method_id, or book with payment_method 'cash'.",
    "details": {}
  }
}`;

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

      <Callout tone="warn" title="No cash on delivery">
        Riders carry no money and collect nothing at the door, so{" "}
        <code>payment_method</code> takes one value —{" "}
        <code>&quot;paystack&quot;</code> — and a delivery cannot be booked
        against a recipient paying on arrival. If your customers expect to pay
        the courier, that has to be settled between you and them before you book.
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

      <Callout tone="warn" title="There is no hosted checkout here">
        The app can send a sender to a Paystack page to finish paying, because a
        person is holding the phone. A partner booking is one server talking to
        another, with nobody to send anywhere — so a{" "}
        <code>paystack</code> booking with no account to debit is refused
        outright rather than dispatched against a payment that could never be
        completed.
      </Callout>

      <h2>Registering an account</h2>
      <CodeTabs
        samples={[
          { label: "curl", lang: "bash", code: REGISTER },
          { label: "JavaScript", lang: "javascript", code: REGISTER_JS },
          { label: "Python", lang: "python", code: REGISTER_PY },
        ]}
      />
      <CodeBlock code={REGISTER_RESPONSE} lang="json" title="201 response" />

      <h3>Fields</h3>
      <RefTable
        caption="Fields accepted when registering a Mobile Money account"
        columns={[
          { key: "name", header: "Field", mono: true },
          { key: "type", header: "Type" },
          { key: "note", header: "Notes" },
        ]}
        rows={payments.fields.map((field) => ({
          name: field.name,
          type: field.type,
          note: field.note,
        }))}
      />

      <h3>{payments.verification.heading}</h3>
      <p>{payments.verification.body}</p>
      <CodeBlock code={BAD_ACCOUNT} lang="json" title="400 response" />
      <Callout title="One exception, worth knowing about">
        {payments.verification.caveat}
      </Callout>

      <p>
        You can hold more than one — a separate account per storefront, or per
        cost centre. <code>GET /partner/payment-methods</code> lists them with
        the default first, and <code>DELETE /partner/payment-methods/&#123;id&#125;</code>{" "}
        removes one. The phone number is stored as you send it; there is no edit
        route, so correcting a number means deleting the account and registering
        it again.
      </p>

      <h2>Booking against it</h2>
      <p>
        Once an account is registered, a Mobile Money booking is an ordinary
        booking with one field changed. The debit runs server-side as the
        delivery is created.
      </p>
      <CodeBlock code={BOOK_MOMO} lang="json" title="Booking body" />

      <p>
        Book before registering an account and you get a <code>400</code> that
        says exactly what is missing:
      </p>
      <CodeBlock code={NO_METHOD} lang="json" title="400 response" />

      <h2>Payment status</h2>
      <p>
        Every delivery carries a <code>payment_status</code> alongside its
        delivery status. The two move independently — that is the part worth
        internalising.
      </p>
      <RefTable
        caption="Payment statuses and what each one means"
        columns={[
          { key: "status", header: "Status", mono: true },
          { key: "meaning", header: "Meaning" },
        ]}
        rows={payments.statuses.map((row) => ({
          status: row.status,
          meaning: row.meaning,
        }))}
      />

      <h2>Rules worth knowing</h2>
      {payments.rules.map((rule) => (
        <div key={rule.heading}>
          <h3>{rule.heading}</h3>
          <p>{rule.body}</p>
        </div>
      ))}

      <div className="not-prose mt-8">
        <a
          href="/developers/dashboard"
          className="inline-flex items-center gap-1.5 text-small font-bold text-signal hover:text-tint-ink"
        >
          Manage your accounts in the dashboard
          <Icon name="arrowRight" size={16} strokeWidth={2.2} />
        </a>
      </div>
    </DocsShell>
  );
}
