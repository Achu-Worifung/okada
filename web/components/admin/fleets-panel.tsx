"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Button,
  CopyValue,
  Field,
  Notice,
  Select,
  formatDate,
} from "@/components/ui";
import { Panel, RefreshButton, UpdatedStamp } from "@/components/console/ui";
import { Icon } from "@/components/icons";
import {
  ApiError,
  adminApi,
  type PlanTier,
  type ProvisionedTenant,
  type TenantSummary,
} from "@/lib/admin-api";

/**
 * Standing a new fleet up.
 *
 * The one screen that creates a tenant — before it, a fleet went live by
 * someone editing the database by hand. It writes three rows (the tenant, its
 * API service account, the owner's console login) and hands back a one-time
 * temporary password that exists nowhere else, so the reveal below is the only
 * chance to capture it.
 *
 * Everything the endpoint cannot do is still a manual step and deliberately
 * outside this form: wildcard DNS for the new subdomain, the SMS sender-ID
 * application, and the signed MSA/DPA. This creates the rows; a person still
 * runs the rest of the onboarding checklist.
 */

const PLAN_OPTIONS: readonly { value: PlanTier; label: string }[] = [
  { value: "starter", label: "Starter — up to 10 riders" },
  { value: "growth", label: "Growth — up to 40 riders, Partner API" },
  { value: "pro", label: "Pro — up to 120 riders, masked calls" },
  { value: "pro_max", label: "Pro Max — unlimited riders" },
];

/** Best-effort suggestion; the operator can always overwrite it. Mirrors the
 *  DNS-label rule the backend enforces. */
function slugify(name: string): string {
  return name
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 63)
    .replace(/-+$/g, "");
}

export function FleetsPanel({
  adminKey,
  onAuthError,
}: {
  adminKey: string;
  onAuthError: () => void;
}) {
  const [fleets, setFleets] = useState<TenantSummary[] | null>(null);
  const [readAt, setReadAt] = useState<Date | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setFleets(await adminApi.tenants(adminKey));
      setReadAt(new Date());
      setLoadError(null);
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 403) return onAuthError();
      setLoadError(
        caught instanceof ApiError ? caught.message : "Could not load the fleet list.",
      );
    } finally {
      setLoading(false);
    }
  }, [adminKey, onAuthError]);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <div className="flex flex-col gap-5">
      <CreateFleetForm adminKey={adminKey} onAuthError={onAuthError} onCreated={load} />

      <Panel
        title="Fleets on the platform"
        description="Every tenant, newest first. Switch into one from the banner above to see its operation."
        action={
          <div className="flex items-center gap-2">
            <UpdatedStamp at={readAt} />
            <RefreshButton onRefresh={load} busy={loading} label="Refresh the fleet list" />
          </div>
        }
      >
        {loadError && <Notice tone="error">{loadError}</Notice>}
        {!loadError && fleets && fleets.length > 0 && (
          <div className="overflow-x-auto">
            <table className="w-full text-small">
              <thead>
                <tr className="border-b border-border text-left text-micro font-bold uppercase tracking-label text-muted">
                  <th className="py-2 pr-4">Fleet</th>
                  <th className="py-2 pr-4">Subdomain</th>
                  <th className="py-2 pr-4">Status</th>
                  <th className="py-2 pr-4">Billing</th>
                  <th className="py-2">Created</th>
                </tr>
              </thead>
              <tbody>
                {[...fleets]
                  .sort((a, b) => b.created_at.localeCompare(a.created_at))
                  .map((f) => (
                    <tr key={f.id} className="border-b border-divider last:border-0">
                      <td className="py-2.5 pr-4 font-bold text-ink">{f.name}</td>
                      <td className="py-2.5 pr-4 font-mono text-secondary">{f.slug}</td>
                      <td className="py-2.5 pr-4 capitalize text-secondary">
                        {f.status.replace(/_/g, " ")}
                      </td>
                      <td className="py-2.5 pr-4 capitalize text-secondary">
                        {f.billing_mode}
                      </td>
                      <td className="py-2.5 text-secondary">{formatDate(f.created_at)}</td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
        )}
        {!loadError && fleets && fleets.length === 0 && (
          <p className="text-small text-muted">No fleets yet.</p>
        )}
        {!loadError && !fleets && (
          <p className="text-small text-muted" role="status">
            Loading…
          </p>
        )}
      </Panel>
    </div>
  );
}

function CreateFleetForm({
  adminKey,
  onAuthError,
  onCreated,
}: {
  adminKey: string;
  onAuthError: () => void;
  onCreated: () => void;
}) {
  const [name, setName] = useState("");
  const [slug, setSlug] = useState("");
  const [slugTouched, setSlugTouched] = useState(false);
  const [ownerEmail, setOwnerEmail] = useState("");
  const [planTier, setPlanTier] = useState<PlanTier>("growth");
  const [legalName, setLegalName] = useState("");
  const [supportPhone, setSupportPhone] = useState("");
  const [licenceRef, setLicenceRef] = useState("");
  const [licenceExpiry, setLicenceExpiry] = useState("");
  const [insuranceRef, setInsuranceRef] = useState("");

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [created, setCreated] = useState<ProvisionedTenant | null>(null);

  const effectiveSlug = slugTouched ? slug : slugify(name);

  function reset() {
    setName("");
    setSlug("");
    setSlugTouched(false);
    setOwnerEmail("");
    setPlanTier("growth");
    setLegalName("");
    setSupportPhone("");
    setLicenceRef("");
    setLicenceExpiry("");
    setInsuranceRef("");
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);

    // Caught here rather than as a server 422 because the licence-expiry field
    // is free text: a "03/01/2027" reaches the backend as an invalid date and
    // comes back as a generic validation error, so name the problem now.
    const expiry = licenceExpiry.trim();
    if (expiry && !/^\d{4}-\d{2}-\d{2}$/.test(expiry)) {
      setError("Licence expiry must be written as YYYY-MM-DD.");
      return;
    }

    setBusy(true);
    try {
      const result = await adminApi.createTenant(adminKey, {
        name: name.trim(),
        slug: effectiveSlug,
        owner_email: ownerEmail.trim(),
        plan_tier: planTier,
        legal_name: legalName.trim() || null,
        support_phone: supportPhone.trim() || null,
        courier_licence_ref: licenceRef.trim() || null,
        licence_expires_at: licenceExpiry.trim() || null,
        insurance_ref: insuranceRef.trim() || null,
      });
      setCreated(result);
      reset();
      onCreated();
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 403) return onAuthError();
      setError(
        caught instanceof ApiError ? caught.message : "Could not create the fleet.",
      );
    } finally {
      setBusy(false);
    }
  }

  if (created) {
    return <FleetCreatedReveal fleet={created} onDismiss={() => setCreated(null)} />;
  }

  return (
    <Panel
      title="New fleet"
      description="Creates the tenant, its API service account and the owner's console login. The owner also gets an email verification link."
    >
      <form onSubmit={submit} className="flex flex-col gap-5">
        {error && <Notice tone="error">{error}</Notice>}

        <div className="grid gap-5 sm:grid-cols-2">
          <Field
            label="Fleet name"
            value={name}
            onChange={setName}
            placeholder="Acme Couriers"
            required
            maxLength={120}
            hint="Shown to riders and on the branded console."
          />
          <Field
            label="Subdomain"
            value={effectiveSlug}
            onChange={(v) => {
              setSlugTouched(true);
              setSlug(v);
            }}
            placeholder="acme-couriers"
            required
            maxLength={63}
            hint="Becomes <slug>.<console domain>. Lowercase letters, digits and hyphens; hard to change later."
          />
          <Field
            label="Owner email"
            type="email"
            value={ownerEmail}
            onChange={setOwnerEmail}
            placeholder="kofi@acme.gh"
            required
            maxLength={255}
            hint="The first console account, role Owner. They invite the rest."
          />
          <Select<PlanTier>
            label="Plan"
            value={planTier}
            onChange={setPlanTier}
            options={PLAN_OPTIONS}
            hint="Entitlements fail closed — the plan gates every paid feature."
          />
        </div>

        <details className="rounded-field border border-border bg-soft/40 px-4 py-3">
          <summary className="cursor-pointer text-small font-bold text-ink">
            Compliance &amp; details
          </summary>
          <p className="mt-1 text-micro text-muted">
            The licence and insurance references are the paper trail that the fleet, not
            us, is the licensed operator. Optional here so a design partner still in
            diligence isn&rsquo;t blocked — but omitting them is a choice.
          </p>
          <div className="mt-4 grid gap-5 sm:grid-cols-2">
            <Field
              label="Legal name"
              value={legalName}
              onChange={setLegalName}
              placeholder="Acme Couriers Ltd"
              maxLength={200}
            />
            <Field
              label="Support phone"
              value={supportPhone}
              onChange={setSupportPhone}
              placeholder="+233 …"
              maxLength={32}
              hint="Shown on the fleet's own tracking pages."
            />
            <Field
              label="Courier licence ref"
              value={licenceRef}
              onChange={setLicenceRef}
              placeholder="GH-COURIER-…"
              maxLength={120}
            />
            <Field
              label="Licence expiry"
              value={licenceExpiry}
              onChange={setLicenceExpiry}
              placeholder="YYYY-MM-DD"
              maxLength={10}
              hint="Diarised so an onboard on a lapsed licence is caught."
            />
            <Field
              label="Insurance ref"
              value={insuranceRef}
              onChange={setInsuranceRef}
              placeholder="INS-…"
              maxLength={120}
            />
          </div>
        </details>

        <div>
          <Button type="submit" busy={busy}>
            <Icon name="plus" size={18} strokeWidth={2.4} />
            Create fleet
          </Button>
        </div>
      </form>
    </Panel>
  );
}

/** The one moment the owner's temporary password exists in a browser. */
function FleetCreatedReveal({
  fleet,
  onDismiss,
}: {
  fleet: ProvisionedTenant;
  onDismiss: () => void;
}) {
  return (
    <div className="rounded-card border border-tint-border bg-tint p-6">
      <h3 className="flex items-center gap-2 text-lead font-extrabold tracking-[-0.02em] text-tint-ink">
        <Icon name="check" size={20} strokeWidth={2.6} />
        {fleet.name} is provisioned
      </h3>
      <p className="measure mt-2 text-small leading-[1.65] text-tint-ink">
        Give the owner ({fleet.owner_email}) the password below — it is stored only as a
        hash and this is the one time it can be shown. They also have an email
        verification link, and can sign in at{" "}
        <span className="font-mono">{fleet.console_url_hint}</span>.
      </p>

      <div className="mt-4">
        <CopyValue value={fleet.temporary_password} label="temporary password" />
      </div>

      <dl className="mt-5 grid grid-cols-2 gap-x-6 gap-y-2 text-small text-tint-ink sm:grid-cols-3">
        <div>
          <dt className="text-micro font-bold uppercase tracking-label opacity-70">
            Subdomain
          </dt>
          <dd className="font-mono">{fleet.slug}</dd>
        </div>
        <div>
          <dt className="text-micro font-bold uppercase tracking-label opacity-70">
            Plan
          </dt>
          <dd className="capitalize">{fleet.plan_tier.replace(/_/g, " ")}</dd>
        </div>
        <div>
          <dt className="text-micro font-bold uppercase tracking-label opacity-70">
            Status
          </dt>
          <dd className="capitalize">{fleet.status}</dd>
        </div>
      </dl>

      <p className="mt-5 text-micro leading-[1.6] text-tint-ink opacity-80">
        Still manual, outside this step: wildcard DNS for the subdomain, the SMS
        sender-ID application, and the signed MSA/DPA.
      </p>

      <button
        type="button"
        onClick={onDismiss}
        className="mt-5 inline-flex h-11 items-center text-small font-bold text-tint-ink underline underline-offset-2"
      >
        I&rsquo;ve saved the password — done
      </button>
    </div>
  );
}
