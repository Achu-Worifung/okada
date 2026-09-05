"use client";

/**
 * What this fleet pays, and how to pay it.
 *
 * Three decisions from earlier slices show up on this one screen, and each of
 * them is visible in the markup:
 *
 * **GHS, VAT-inclusive, one number.** Prices are cedi-native (§3.3). A Ghanaian
 * SME seeing a dollar figure has to do the FX in their head and wonder what
 * their bank will charge; seeing one cedi number is the whole reason we took
 * the FX risk onto ourselves.
 *
 * **The three tax lines are itemised, not blended.** Ghana's VAT Act 2025 is
 * 15% VAT + 2.5% NHIL + 2.5% GETFund, and the 2026 reform made NHIL and
 * GETFund reclaimable as input tax for the first time. A fleet handed a single
 * "VAT 20%" line cannot reclaim the 5%, and their accountant will say so. This
 * is the difference between an invoice they can use and one they re-key.
 *
 * **An overdue invoice is a reminder with account details on it**, not a
 * dunning threat with a broken card form. Collection is bank transfer by
 * design (risk B1: Ghanaian banks disable international card payments by
 * default and the setting resets), so there is nothing to click and nothing to
 * retry — a fleet that has not yet made a transfer is not a fleet refusing to
 * pay.
 *
 * A `RESELLER` tenant is billed by nobody here and sees none of it.
 */

import { usePathname, useRouter } from "next/navigation";
import { useCallback } from "react";
import { Notice } from "@/components/ui";
import { EmptyState, Panel, StatCard, relativeTime } from "@/components/console/ui";
import {
  fleetApi,
  type BillingOverview,
  type Invoice,
  type TaxLine,
} from "@/lib/fleet-api";
import { onSessionLost } from "@/lib/console-session";
import { useLiveQuery, POLL_ELSEWHERE } from "@/lib/live/use-live-query";

/** Minor units, in the invoice's own currency. Never converted. */
function cedis(minor: number, currency = "ghs"): string {
  const symbol = currency.toLowerCase() === "ghs" ? "GH₵" : `${currency.toUpperCase()} `;
  return `${symbol}${(minor / 100).toLocaleString("en-GH", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

export function BillingView() {
  const router = useRouter();
  const pathname = usePathname();
  const overview = useLiveQuery<BillingOverview>({
    fetcher: fleetApi.billing,
    intervals: { foreground: POLL_ELSEWHERE },
    errorMessage: "Couldn't load your billing just now.",
    onAuthError: onSessionLost(router.replace, pathname),
  });
  const invoices = useLiveQuery<Invoice[]>({
    fetcher: useCallback(() => fleetApi.invoices(), []),
    enabled: overview.data?.billing_mode !== "reseller",
    intervals: { foreground: POLL_ELSEWHERE },
  });

  if (overview.loading && !overview.data) {
    return <div className="h-64 animate-pulse rounded-card border border-border bg-soft" />;
  }
  if (!overview.data) {
    return <Notice tone="error">{overview.error ?? "Billing is unavailable."}</Notice>;
  }

  const data = overview.data;

  if (data.billing_mode === "reseller") {
    return (
      <Notice tone="info" icon="receipt">
        Your account is handled by your reseller — they invoice you directly, so
        there is nothing to pay here.
      </Notice>
    );
  }

  const spend = data.provider_spend_minor;
  const budget = data.provider_budget_minor;
  const nearCap = budget !== null && budget > 0 && spend / budget >= 0.8;

  return (
    <div className="space-y-6">
      {data.tenant_status === "past_due" && data.current && (
        <Notice tone="info" icon="clock">
          Invoice {data.current.number ?? "—"} is past its due date. Dispatch and
          tracking carry on as normal — this is a reminder, not a cut-off. The
          transfer details are below.
        </Notice>
      )}

      <div className="grid gap-3 sm:grid-cols-3">
        <StatCard
          icon="receipt"
          label="Your plan"
          value={data.plan?.name ?? "None"}
          sub={
            data.plan
              ? `${cedis(data.plan.price_minor, data.plan.currency)} ${data.plan.billing_interval}, VAT included`
              : undefined
          }
        />
        <StatCard
          icon="package"
          label="Riders included"
          value={data.plan?.max_active_riders ?? "Unlimited"}
        />
        <StatCard
          icon="bolt"
          label="Provider spend this month"
          value={cedis(spend)}
          tone={nearCap ? "warn" : "neutral"}
          sub={
            budget === null
              ? "No cap set"
              : `of ${cedis(budget)} cap${nearCap ? " — close to the limit" : ""}`
          }
        />
      </div>

      {data.current && (
        <Panel
          title={`This period — ${data.current.number ?? "draft"}`}
          description={`${data.current.period_start} to ${data.current.period_end}`}
        >
          <InvoiceLines invoice={data.current} />
        </Panel>
      )}

      {data.payment_instructions && (
        <Panel
          title="How to pay"
          description="Bank transfer. No card, no portal, nothing to keep working."
        >
          <pre className="whitespace-pre-wrap rounded-card border border-border bg-soft p-4 font-mono text-micro text-ink">
            {data.payment_instructions}
          </pre>
          <p className="measure mt-3 text-micro text-muted">
            Quote the invoice number on the transfer. If your finance team
            withholds tax at source, send the certificate reference with it and
            the invoice settles in full.
          </p>
        </Panel>
      )}

      <Panel title="Invoices">
        {(invoices.data ?? []).length === 0 ? (
          <EmptyState
            icon="receipt"
            title="Nothing invoiced yet"
            body="Your first invoice appears at the end of your first billing period."
          />
        ) : (
          <ul className="divide-y divide-border">
            {(invoices.data ?? []).map((invoice) => (
              <li key={invoice.id} className="py-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="min-w-0">
                    <p className="text-small font-bold text-ink">
                      {invoice.number ?? "Draft"}
                    </p>
                    <p className="text-micro text-muted">
                      {invoice.period_start} to {invoice.period_end}
                      {invoice.issued_at
                        ? ` · issued ${relativeTime(invoice.issued_at)}`
                        : ""}
                    </p>
                  </div>
                  <div className="text-right">
                    <p className="text-small font-bold text-ink">
                      {cedis(invoice.total_minor, invoice.currency)}
                    </p>
                    <InvoiceStatus invoice={invoice} />
                  </div>
                </div>
                <div className="mt-3">
                  <InvoiceLines invoice={invoice} />
                </div>
              </li>
            ))}
          </ul>
        )}
      </Panel>
    </div>
  );
}

function InvoiceStatus({ invoice }: { invoice: Invoice }) {
  const outstanding = invoice.total_minor - invoice.settled_minor;
  if (invoice.status === "paid") {
    return <p className="text-micro font-bold text-signal">Settled</p>;
  }
  if (invoice.status === "part_paid") {
    return (
      <p className="text-micro text-muted">
        {cedis(outstanding, invoice.currency)} outstanding
      </p>
    );
  }
  return <p className="text-micro text-muted">{invoice.status.replace("_", " ")}</p>;
}

function InvoiceLines({ invoice }: { invoice: Invoice }) {
  return (
    <dl className="rounded-card border border-border bg-surface">
      <Line label="Subscription" value={cedis(invoice.subscription_minor, invoice.currency)} />
      {invoice.overage_minor > 0 && (
        <Line label="Dispatches over your plan" value={cedis(invoice.overage_minor, invoice.currency)} />
      )}
      {invoice.pass_through_minor > 0 && (
        <Line
          label="Provider costs passed through"
          value={cedis(invoice.pass_through_minor, invoice.currency)}
        />
      )}
      <Line label="Subtotal" value={cedis(invoice.subtotal_minor, invoice.currency)} />
      {/* Itemised, never blended — see the note at the top of this file. */}
      {invoice.tax_lines.map((line: TaxLine) => (
        <Line
          key={line.label}
          label={`${line.label} (${(line.rate_bps / 100).toFixed(1)}%)`}
          value={cedis(line.amount_minor, invoice.currency)}
          muted
        />
      ))}
      <Line
        label="Total"
        value={cedis(invoice.total_minor, invoice.currency)}
        strong
      />
    </dl>
  );
}

function Line({
  label,
  value,
  muted,
  strong,
}: {
  label: string;
  value: string;
  muted?: boolean;
  strong?: boolean;
}) {
  return (
    <div
      className={`flex items-center justify-between gap-4 border-b border-divider px-4 py-2.5 last:border-b-0 ${
        strong ? "bg-soft" : ""
      }`}
    >
      <dt className={`text-small ${muted ? "text-muted" : "text-secondary"}`}>
        {label}
      </dt>
      <dd
        className={`tabular-nums ${
          strong ? "text-body font-extrabold text-ink" : "text-small text-ink"
        }`}
      >
        {value}
      </dd>
    </div>
  );
}
