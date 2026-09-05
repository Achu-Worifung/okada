"use client";

/**
 * Recording a transfer that has landed.
 *
 * The manual half of how we actually get paid, and manual on purpose (§3.3).
 * Collecting by bank transfer is what lets us invoice a Ghanaian fleet without
 * a local entity, a payment service provider, or a card their bank keeps
 * re-blocking — risk **B1**, which every vendor switch was found not to solve
 * because the constraint is *entity*, not vendor. At this number of tenants
 * recording a transfer is a five-minute job and should not pretend to be more.
 *
 * The withholding-tax pair is the part that matters and the part that is easy
 * to get wrong. A Ghanaian company paying a non-resident for services withholds
 * tax at source and remits it to the GRA, so an invoice can be **settled in
 * full while less than face value arrives**. That shortfall is not a debt — it
 * is tax paid on our behalf — but only if there is a certificate. Without one
 * the same payment is simply money we have not received, and the invoice stays
 * part-paid. So the certificate field sits next to the amount rather than
 * somewhere else, and the copy says what it decides.
 */

import { useEffect, useState } from "react";
import { Button, Field, Notice } from "@/components/ui";
import { Panel } from "@/components/console/ui";
import { ApiError, adminApi, impersonatedTenant } from "@/lib/admin-api";

export function BillingPanel({ adminKey }: { adminKey: string }) {
  const [invoiceId, setInvoiceId] = useState("");
  const [amount, setAmount] = useState("");
  const [reference, setReference] = useState("");
  const [wht, setWht] = useState("");
  const [certificate, setCertificate] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);

  const [inside, setInside] = useState<string | null>(null);
  useEffect(() => setInside(impersonatedTenant()), []);

  async function record() {
    setBusy(true);
    setError(null);
    setDone(null);
    try {
      const result = await adminApi.recordPayment(adminKey, invoiceId.trim(), {
        amount_minor: Math.round(Number(amount) * 100),
        rail: "bank_transfer",
        reference: reference.trim() || null,
        wht_amount_minor: wht ? Math.round(Number(wht) * 100) : 0,
        wht_certificate_ref: certificate.trim() || null,
      });
      setDone(
        `Invoice is now ${result.status.replace("_", " ")} — GH₵${(
          result.settled_minor / 100
        ).toFixed(2)} settled.`,
      );
      setInvoiceId("");
      setAmount("");
      setReference("");
      setWht("");
      setCertificate("");
    } catch (caught) {
      setError(
        caught instanceof ApiError ? caught.message : "Couldn't record that.",
      );
    } finally {
      setBusy(false);
    }
  }

  if (!inside) {
    return (
      <Notice tone="info" icon="receipt">
        An invoice belongs to a fleet, so recording a payment against one means
        switching into that fleet first — on the record, like every other
        cross-tenant read. Use the switcher above.
      </Notice>
    );
  }

  return (
    <Panel
      title="Record a transfer"
      description="A payment that has arrived in the bank. Quote the invoice from the customer's reference."
    >
      {error && (
        <div className="mb-4">
          <Notice tone="error">{error}</Notice>
        </div>
      )}
      {done && (
        <div className="mb-4">
          <Notice tone="success">{done}</Notice>
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-2">
        <Field
          label="Invoice id"
          hint="The UUID from the fleet's billing page."
          value={invoiceId}
          onChange={setInvoiceId}
        />
        <Field
          label="Amount received (GH₵)"
          hint="What actually landed, not the invoice face value."
          value={amount}
          onChange={setAmount}
          inputMode="decimal"
        />
        <Field
          label="Their transfer reference"
          hint="So this row can be matched back to the statement by hand later — which is how it will be matched."
          value={reference}
          onChange={setReference}
          maxLength={120}
        />
        <div />
        <Field
          label="Tax they withheld (GH₵)"
          hint="Leave blank unless they withheld at source."
          value={wht}
          onChange={setWht}
          inputMode="decimal"
        />
        <Field
          label="Withholding certificate reference"
          // The field that decides whether an invoice closes. Said plainly,
          // because it should never be filled in on the strength of a phone
          // call.
          hint="Without this the withheld amount is not settled — it is just money we have not received, and the invoice stays part-paid."
          value={certificate}
          onChange={setCertificate}
          maxLength={120}
        />
      </div>

      <div className="mt-5">
        <Button
          busy={busy}
          disabled={!invoiceId.trim() || !amount.trim()}
          onClick={record}
        >
          Record it
        </Button>
      </div>
    </Panel>
  );
}
