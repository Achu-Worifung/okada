"use client";

import { useState } from "react";
import {
  Button,
  Field,
  Notice,
  Select,
  StatusChip,
} from "@/components/developers/ui";
import { Icon } from "@/components/icons";
import {
  ApiError,
  developerApi,
  type MomoProvider,
  type PaymentMethod,
} from "@/lib/api";

const PROVIDERS: readonly { value: MomoProvider; label: string }[] = [
  { value: "mtn", label: "MTN Mobile Money" },
  { value: "vodafone", label: "Telecel (Vodafone) Cash" },
  { value: "airteltigo", label: "AirtelTigo Money" },
];

const PROVIDER_LABEL = Object.fromEntries(
  PROVIDERS.map((p) => [p.value, p.label]),
) as Record<MomoProvider, string>;

const SUPPORT_EMAIL = "developers@okadadrop.com";

/**
 * The Mobile Money accounts this partner's deliveries are debited from.
 *
 * This is the panel that makes a `paystack` booking possible at all: without an
 * account here the Partner API refuses one, because a server has nobody to send
 * to a checkout page. It sits above the keys for that reason — a developer who
 * mints a key and starts booking should have passed this on the way.
 */
export function BillingPanel({
  token,
  methods,
  onChanged,
}: {
  token: string;
  /** null when the fetch failed — unknown, which is not the same as none. */
  methods: PaymentMethod[] | null;
  onChanged: () => void;
}) {
  const [error, setError] = useState<string | null>(null);

  if (methods === null) {
    return (
      <section className="mt-14">
        <h2 className="text-h3 text-ink">Billing</h2>
        <div className="mt-5">
          <Notice tone="error">
            Could not load your billing accounts, so this panel can&rsquo;t tell
            you whether Mobile Money bookings will go through. Your keys are
            unaffected. If this persists, the API may be running a version
            without billing — mail {SUPPORT_EMAIL}.
          </Notice>
        </div>
      </section>
    );
  }

  return (
    <section className="mt-14">
      <div className="flex flex-wrap items-baseline justify-between gap-3">
        <h2 className="text-h3 text-ink">Billing</h2>
        {methods.length > 0 && (
          <p className="text-small text-muted">
            {methods.length} account{methods.length === 1 ? "" : "s"}
          </p>
        )}
      </div>
      <p className="measure mt-1.5 text-small text-secondary">
        The Mobile Money accounts your fares are debited from. Deliveries are
        prepaid and riders carry no cash, so until one of these exists every
        booking you make is refused.
      </p>

      {error && (
        <div className="mt-5">
          <Notice tone="error">{error}</Notice>
        </div>
      )}

      <AddMethodForm
        token={token}
        hasMethods={methods.length > 0}
        onAdded={onChanged}
        onError={setError}
      />

      {methods.length === 0 ? (
        <div className="mt-6 rounded-card border border-dashed border-border px-6 py-10 text-center">
          <Icon
            name="wallet"
            size={26}
            strokeWidth={1.6}
            className="mx-auto text-muted"
          />
          <p className="mt-3 text-body font-extrabold text-ink">
            No account registered — you cannot book yet
          </p>
          <p className="measure mx-auto mt-1.5 text-small text-secondary">
            Add the Mobile Money account your fares should come off. Every
            booking is refused until one is here, so this is the step to do
            before you write the booking call.
          </p>
        </div>
      ) : (
        <ul className="mt-6 divide-y divide-divider border-y border-border">
          {methods.map((method) => (
            <MethodRow
              key={method.id}
              method={method}
              token={token}
              onChanged={onChanged}
              onError={setError}
            />
          ))}
        </ul>
      )}
    </section>
  );
}

function MethodRow({
  method,
  token,
  onChanged,
  onError,
}: {
  method: PaymentMethod;
  token: string;
  onChanged: () => void;
  onError: (message: string | null) => void;
}) {
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);

  async function remove() {
    setBusy(true);
    onError(null);
    try {
      await developerApi.deletePaymentMethod(token, method.id);
      onChanged();
    } catch (caught) {
      onError(
        caught instanceof ApiError
          ? caught.message
          : "Could not remove the account.",
      );
      setBusy(false);
      setConfirming(false);
    }
  }

  return (
    <li className="flex flex-wrap items-center justify-between gap-x-5 gap-y-3 py-4">
      <div className="min-w-0">
        <p className="flex flex-wrap items-center gap-2.5 text-body font-semibold text-ink">
          {method.account_name}
          {method.is_default && <StatusChip tone="live">Default</StatusChip>}
        </p>
        <p className="mt-1 text-micro text-muted">
          {PROVIDER_LABEL[method.provider] ?? method.provider} · {method.phone}
        </p>
      </div>

      {confirming ? (
        <div className="flex flex-wrap items-center gap-2">
          {/* Named rather than "Are you sure?": the cost of removing the wrong
              account is a booking that starts failing tomorrow. */}
          <p className="text-small font-semibold text-ink">
            Remove {method.account_name}?
          </p>
          <Button variant="danger" busy={busy} onClick={remove}>
            Remove
          </Button>
          <Button variant="secondary" onClick={() => setConfirming(false)}>
            Keep
          </Button>
        </div>
      ) : (
        <button
          type="button"
          onClick={() => setConfirming(true)}
          className="py-2 text-small font-bold text-secondary transition-colors duration-150 hover:text-[#a3211e]"
        >
          Remove
        </button>
      )}
    </li>
  );
}

function AddMethodForm({
  token,
  hasMethods,
  onAdded,
  onError,
}: {
  token: string;
  hasMethods: boolean;
  onAdded: () => void;
  onError: (message: string | null) => void;
}) {
  const [open, setOpen] = useState(false);
  const [provider, setProvider] = useState<MomoProvider>("mtn");
  const [phone, setPhone] = useState("");
  const [accountName, setAccountName] = useState("");
  const [isDefault, setIsDefault] = useState(false);
  const [busy, setBusy] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    onError(null);
    setBusy(true);
    try {
      await developerApi.addPaymentMethod(token, {
        provider,
        phone: phone.trim(),
        account_name: accountName.trim(),
        is_default: isDefault,
      });
      setPhone("");
      setAccountName("");
      setIsDefault(false);
      setProvider("mtn");
      setOpen(false);
      onAdded();
    } catch (caught) {
      onError(
        caught instanceof ApiError
          ? caught.message
          : "Could not register the account.",
      );
    } finally {
      setBusy(false);
    }
  }

  if (!open) {
    return (
      <div className="mt-5">
        <Button onClick={() => setOpen(true)}>
          <Icon name="plus" size={18} strokeWidth={2.4} />
          Add an account
        </Button>
      </div>
    );
  }

  return (
    <form
      onSubmit={submit}
      className="mt-5 flex flex-col gap-5 rounded-card border border-border p-5"
    >
      <Select
        label="Network"
        value={provider}
        options={PROVIDERS}
        onChange={setProvider}
      />
      <Field
        label="Mobile Money number"
        value={phone}
        onChange={setPhone}
        placeholder="+233241112222"
        required
        maxLength={20}
        hint="The number the fares come off. Ghana format."
      />
      <Field
        label="Account name"
        value={accountName}
        onChange={setAccountName}
        placeholder="Acme Shop Ltd"
        required
        maxLength={120}
        hint="We check this number with the network before saving it, and keep the holder's name when it has one."
      />

      {/* Offered only when there is a default to displace. The first account
          registered becomes the default whatever this says, so showing it then
          would be a control that does nothing. */}
      {hasMethods && (
        <label className="flex items-start gap-3 text-small text-ink">
          <input
            type="checkbox"
            checked={isDefault}
            onChange={(e) => setIsDefault(e.target.checked)}
            className="mt-0.5 h-5 w-5 flex-none rounded-[0.3rem] border-border text-signal focus:ring-signal"
          />
          <span>
            Make this the default
            <span className="mt-0.5 block text-micro text-muted">
              Bookings that name no account are debited from the default.
            </span>
          </span>
        </label>
      )}

      <div className="flex flex-wrap gap-2">
        <Button type="submit" busy={busy}>
          Register account
        </Button>
        <Button
          type="button"
          variant="secondary"
          onClick={() => {
            setOpen(false);
            onError(null);
          }}
        >
          Cancel
        </Button>
      </div>
    </form>
  );
}
