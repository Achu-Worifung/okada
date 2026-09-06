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
import { ConfirmAction, Panel, RefreshButton, UpdatedStamp } from "@/components/console/ui";
import { Icon } from "@/components/icons";
import {
  ApiError,
  adminApi,
  type BillingMode,
  type PlanTier,
  type ProvisionedTenant,
  type TenantDetail,
  type TenantStatus,
  type TenantSummary,
  type TenantUpdateRequest,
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

const STATUS_OPTIONS: readonly { value: TenantStatus; label: string }[] = [
  { value: "trial", label: "Trial" },
  { value: "active", label: "Active" },
  { value: "past_due", label: "Past due" },
  { value: "suspended", label: "Suspended — blocks new bookings" },
  { value: "churned", label: "Churned" },
];

const BILLING_MODE_OPTIONS: readonly { value: BillingMode; label: string }[] = [
  { value: "direct", label: "Direct — we invoice them" },
  { value: "reseller", label: "Reseller — a reseller invoices them" },
];

const STATUS_TONE: Record<TenantStatus, { text: string; bg: string }> = {
  trial: { text: "text-slate", bg: "bg-soft" },
  active: { text: "text-tint-ink", bg: "bg-tint" },
  past_due: { text: "text-[#8a5e13]", bg: "bg-[#fbf1de]" },
  suspended: { text: "text-[#a3211e]", bg: "bg-[#fdf3f2]" },
  churned: { text: "text-muted", bg: "bg-soft" },
};

function TenantStatusPill({ status }: { status: TenantStatus }) {
  const tone = STATUS_TONE[status];
  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-1 text-micro font-bold capitalize ${tone.bg} ${tone.text}`}
    >
      {status.replace(/_/g, " ")}
    </span>
  );
}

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
  const [expanded, setExpanded] = useState<string | null>(null);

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
        description="Every tenant, newest first. Open one to change its plan, status or details — switch into it from the banner above to see its operation."
        action={
          <div className="flex items-center gap-2">
            <UpdatedStamp at={readAt} />
            <RefreshButton onRefresh={load} busy={loading} label="Refresh the fleet list" />
          </div>
        }
      >
        {loadError && <Notice tone="error">{loadError}</Notice>}
        {!loadError && fleets && fleets.length > 0 && (
          <ul className="flex flex-col gap-3">
            {[...fleets]
              .sort((a, b) => b.created_at.localeCompare(a.created_at))
              .map((f) => (
                <FleetRow
                  key={f.id}
                  fleet={f}
                  adminKey={adminKey}
                  expanded={expanded === f.id}
                  onToggle={() => setExpanded((cur) => (cur === f.id ? null : f.id))}
                  onAuthError={onAuthError}
                  onSaved={load}
                />
              ))}
          </ul>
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

function FleetRow({
  fleet,
  adminKey,
  expanded,
  onToggle,
  onAuthError,
  onSaved,
}: {
  fleet: TenantSummary;
  adminKey: string;
  expanded: boolean;
  onToggle: () => void;
  onAuthError: () => void;
  /** The fleet list may need to change too — its status, billing mode or
   *  name all show in the collapsed row. */
  onSaved: () => void;
}) {
  return (
    <li className="overflow-hidden rounded-card border border-border bg-surface">
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={expanded}
        className="flex w-full items-center gap-4 p-4 text-left transition-colors duration-150 hover:bg-soft"
      >
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="truncate text-body font-semibold text-ink">{fleet.name}</span>
            <TenantStatusPill status={fleet.status} />
          </div>
          <p className="mt-1 truncate text-micro text-secondary">
            {fleet.slug}
            {" · "}
            <span className="capitalize">{fleet.billing_mode}</span> billing
            {" · created "}
            {formatDate(fleet.created_at)}
          </p>
        </div>
        <Icon
          name="chevronDown"
          size={18}
          strokeWidth={2}
          className={`flex-none text-muted transition-transform duration-200 ${expanded ? "rotate-180" : ""}`}
        />
      </button>

      {expanded && (
        <EditFleetForm
          fleetId={fleet.id}
          adminKey={adminKey}
          onAuthError={onAuthError}
          onSaved={onSaved}
        />
      )}
    </li>
  );
}

/** What each field held when the detail last loaded (or last saved) — the
 *  baseline a save diffs against, so a PATCH only ever carries what actually
 *  changed. Loaded lazily: the list a fleet appears in doesn't carry its
 *  compliance fields or plan, only the roster row does. */
function EditFleetForm({
  fleetId,
  adminKey,
  onAuthError,
  onSaved,
}: {
  fleetId: string;
  adminKey: string;
  onAuthError: () => void;
  onSaved: () => void;
}) {
  const [baseline, setBaseline] = useState<TenantDetail | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [name, setName] = useState("");
  const [legalName, setLegalName] = useState("");
  const [supportPhone, setSupportPhone] = useState("");
  const [status, setStatus] = useState<TenantStatus>("trial");
  const [planTier, setPlanTier] = useState<PlanTier>("growth");
  const [billingMode, setBillingMode] = useState<BillingMode>("direct");
  const [licenceRef, setLicenceRef] = useState("");
  const [licenceExpiry, setLicenceExpiry] = useState("");
  const [insuranceRef, setInsuranceRef] = useState("");

  const [busy, setBusy] = useState(false);
  const [armed, setArmed] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);

  const applyBaseline = useCallback((detail: TenantDetail) => {
    // A tenant always has a plan in practice (provisioning requires one), but
    // the type allows null. Coerced here rather than left null, so the diff
    // below has one real value to compare the dropdown against instead of a
    // permanent, meaningless "changed".
    const resolvedPlan = detail.plan_tier ?? "growth";
    setBaseline({ ...detail, plan_tier: resolvedPlan });
    setName(detail.name);
    setLegalName(detail.legal_name ?? "");
    setSupportPhone(detail.support_phone ?? "");
    setStatus(detail.status);
    setPlanTier(resolvedPlan);
    setBillingMode(detail.billing_mode);
    setLicenceRef(detail.courier_licence_ref ?? "");
    setLicenceExpiry(detail.licence_expires_at ?? "");
    setInsuranceRef(detail.insurance_ref ?? "");
  }, []);

  useEffect(() => {
    let cancelled = false;
    adminApi
      .tenant(adminKey, fleetId)
      .then((detail) => {
        if (!cancelled) applyBaseline(detail);
      })
      .catch((caught) => {
        if (cancelled) return;
        if (caught instanceof ApiError && caught.status === 403) return onAuthError();
        setLoadError(
          caught instanceof ApiError ? caught.message : "Could not load this fleet.",
        );
      });
    return () => {
      cancelled = true;
    };
  }, [adminKey, fleetId, applyBaseline, onAuthError]);

  if (loadError) {
    return (
      <div className="border-t border-divider p-4 sm:p-5">
        <Notice tone="error">{loadError}</Notice>
      </div>
    );
  }
  if (!baseline) {
    return (
      <p className="border-t border-divider p-4 text-small text-muted sm:p-5" role="status">
        Loading…
      </p>
    );
  }

  // Only what actually changed — the same shape the settings panel uses a
  // PATCH for, so two operators sharing the admin key never clobber a field
  // neither of them touched.
  const patch: TenantUpdateRequest = {};
  if (name.trim() !== baseline.name) patch.name = name.trim();
  if ((legalName.trim() || null) !== baseline.legal_name) {
    patch.legal_name = legalName.trim() || null;
  }
  if ((supportPhone.trim() || null) !== baseline.support_phone) {
    patch.support_phone = supportPhone.trim() || null;
  }
  if (status !== baseline.status) patch.status = status;
  if (planTier !== baseline.plan_tier) patch.plan_tier = planTier;
  if (billingMode !== baseline.billing_mode) patch.billing_mode = billingMode;
  if ((licenceRef.trim() || null) !== baseline.courier_licence_ref) {
    patch.courier_licence_ref = licenceRef.trim() || null;
  }
  if ((licenceExpiry.trim() || null) !== baseline.licence_expires_at) {
    patch.licence_expires_at = licenceExpiry.trim() || null;
  }
  if ((insuranceRef.trim() || null) !== baseline.insurance_ref) {
    patch.insurance_ref = insuranceRef.trim() || null;
  }
  const dirty = Object.keys(patch).length > 0;
  // Blocks new bookings the moment it saves — the one change here that isn't
  // just paperwork, so it gets a confirm rather than a plain click.
  const suspending = patch.status === "suspended" && baseline.status !== "suspended";

  async function save() {
    setError(null);
    setDone(null);

    const expiry = licenceExpiry.trim();
    if (expiry && !/^\d{4}-\d{2}-\d{2}$/.test(expiry)) {
      setError("Licence expiry must be written as YYYY-MM-DD.");
      return;
    }

    setBusy(true);
    try {
      const result = await adminApi.updateTenant(adminKey, fleetId, patch);
      applyBaseline(result);
      setArmed(false);
      setDone("Saved.");
      onSaved();
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 403) return onAuthError();
      setError(
        caught instanceof ApiError ? caught.message : "Could not save these changes.",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-5 border-t border-divider bg-soft/40 p-4 sm:p-5">
      {error && <Notice tone="error">{error}</Notice>}
      {done && !dirty && <Notice tone="success">{done}</Notice>}

      <div className="grid gap-5 sm:grid-cols-2">
        <Field label="Fleet name" value={name} onChange={setName} required maxLength={120} />
        <div>
          <p className="text-small font-bold tracking-label text-ink">Subdomain</p>
          <p className="mt-2 flex h-12 items-center rounded-field border border-dashed border-border bg-surface px-4 font-mono text-body text-secondary">
            {baseline.slug}
          </p>
          <p className="mt-1.5 text-micro text-muted">
            The console subdomain. Not editable here — changing it breaks every
            bookmark the fleet has.
          </p>
        </div>
        <Select<TenantStatus>
          label="Status"
          value={status}
          onChange={setStatus}
          options={STATUS_OPTIONS}
          hint="Suspended blocks new bookings only — anything already in flight still completes."
        />
        <Select<PlanTier>
          label="Plan"
          value={planTier}
          onChange={setPlanTier}
          options={PLAN_OPTIONS}
          hint="Entitlements fail closed — the plan gates every paid feature."
        />
        <Select<BillingMode>
          label="Billing mode"
          value={billingMode}
          onChange={setBillingMode}
          options={BILLING_MODE_OPTIONS}
        />
        <Field
          label="Support phone"
          value={supportPhone}
          onChange={setSupportPhone}
          placeholder="+233 …"
          maxLength={32}
          hint="Shown on the fleet's own tracking pages."
        />
      </div>

      <details className="rounded-field border border-border bg-surface px-4 py-3">
        <summary className="cursor-pointer text-small font-bold text-ink">
          Compliance &amp; details
        </summary>
        <div className="mt-4 grid gap-5 sm:grid-cols-2">
          <Field
            label="Legal name"
            value={legalName}
            onChange={setLegalName}
            placeholder="Acme Couriers Ltd"
            maxLength={200}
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

      {suspending ? (
        <ConfirmAction
          label="Save changes"
          confirmLabel="Yes, suspend this fleet"
          tone="danger"
          consequence={
            <>
              {baseline.name} won&rsquo;t be able to book new jobs the moment
              this saves. Everything already in flight still completes.
              {dirty && Object.keys(patch).length > 1
                ? " The other changes below save with it."
                : ""}
            </>
          }
          disabled={!dirty}
          busy={busy}
          armed={armed}
          onArmedChange={setArmed}
          onConfirm={save}
        />
      ) : (
        <div>
          <Button type="button" busy={busy} disabled={!dirty} onClick={save}>
            Save changes
          </Button>
        </div>
      )}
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
