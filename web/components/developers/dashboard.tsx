"use client";

import { useCallback, useEffect, useState } from "react";
import { AuthPanel } from "@/components/developers/auth-panel";
import { BillingPanel } from "@/components/developers/billing-panel";
import { KeyCard } from "@/components/developers/key-card";
import {
  Button,
  CopyValue,
  Field,
  Notice,
  StatusChip,
  formatDate,
} from "@/components/developers/ui";
import { Icon } from "@/components/icons";
import {
  ApiError,
  API_BASE_URL,
  developerApi,
  readToken,
  writeToken,
  type ApiKey,
  type AuthResponse,
  type Delivery,
  type Developer,
  type IssuedApiKey,
  type PaymentMethod,
} from "@/lib/api";

/**
 * The developer dashboard.
 *
 * Entirely client-side: the token lives in this browser and every request goes
 * straight to the OkadaDrop API, so the Next server never sees a credential and this
 * page can be served as static HTML like the rest of the site.
 */
export function Dashboard() {
  const [token, setToken] = useState<string | null>(null);
  const [developer, setDeveloper] = useState<Developer | null>(null);
  const [keys, setKeys] = useState<ApiKey[]>([]);
  // null = the billing fetch failed, which is not the same as "none registered".
  const [methods, setMethods] = useState<PaymentMethod[] | null>(null);
  const [deliveries, setDeliveries] = useState<Delivery[]>([]);
  // Until the stored token has been read and checked we render neither the
  // signed-out nor the signed-in view — flashing the sign-in form at a
  // signed-in developer on every reload is worse than a moment of nothing.
  const [restoring, setRestoring] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const signOut = useCallback(() => {
    writeToken(null);
    setToken(null);
    setDeveloper(null);
    setKeys([]);
    setMethods(null);
    setDeliveries([]);
  }, []);

  /**
   * Pull everything the console renders.
   *
   * Only the account and its keys are load-bearing: without them there is no
   * dashboard to draw. Billing and activity are fetched alongside but never
   * allowed to fail the whole load — a backend that 404s one of them (an older
   * deployment that predates the endpoint, say) would otherwise take the token
   * down with it and sign a developer out of a perfectly good session.
   *
   * Their failures resolve to `null`, which the panels read as "couldn't ask"
   * and say so. An empty array would claim something we don't know.
   */
  const load = useCallback(
    async (active: string) => {
      const [me, minted] = await Promise.all([
        developerApi.me(active),
        developerApi.listKeys(active),
      ]);
      setDeveloper(me);
      setKeys(minted);

      const [billing, booked] = await Promise.all([
        developerApi.listPaymentMethods(active).catch(() => null),
        developerApi.listDeliveries(active).catch(() => null),
      ]);
      setMethods(billing);
      setDeliveries(booked ?? []);
    },
    [],
  );

  useEffect(() => {
    const stored = readToken();
    if (!stored) {
      setRestoring(false);
      return;
    }
    let cancelled = false;
    load(stored)
      .then(() => {
        if (!cancelled) setToken(stored);
      })
      .catch((caught) => {
        if (cancelled) return;
        if (caught instanceof ApiError && caught.isUnauthorized) writeToken(null);
        else setError(caught instanceof ApiError ? caught.message : null);
      })
      .finally(() => {
        if (!cancelled) setRestoring(false);
      });
    return () => {
      cancelled = true;
    };
  }, [load]);

  const refresh = useCallback(async () => {
    if (!token) return;
    try {
      await load(token);
    } catch (caught) {
      if (caught instanceof ApiError && caught.isUnauthorized) signOut();
      else setError(caught instanceof ApiError ? caught.message : null);
    }
  }, [token, load, signOut]);

  function onAuthenticated(auth: AuthResponse) {
    writeToken(auth.access_token);
    setToken(auth.access_token);
    setDeveloper(auth.developer);
    setKeys([]);
    setMethods(null);
    setDeliveries([]);
    setError(null);
  }

  if (restoring) {
    return (
      <p className="py-12 text-center text-small text-muted" role="status">
        Loading your account…
      </p>
    );
  }

  if (!token || !developer) {
    return (
      <>
        {error && (
          <div className="mx-auto mb-6 max-w-[26rem]">
            <Notice tone="error">{error}</Notice>
          </div>
        )}
        <AuthPanel onAuthenticated={onAuthenticated} />
      </>
    );
  }

  return (
    <Console
      developer={developer}
      token={token}
      keys={keys}
      methods={methods}
      deliveries={deliveries}
      error={error}
      onRefresh={refresh}
      onSignOut={signOut}
    />
  );
}

function Console({
  developer,
  token,
  keys,
  methods,
  deliveries,
  error,
  onRefresh,
  onSignOut,
}: {
  developer: Developer;
  token: string;
  keys: ApiKey[];
  methods: PaymentMethod[] | null;
  deliveries: Delivery[];
  error: string | null;
  onRefresh: () => void;
  onSignOut: () => void;
}) {
  const [issued, setIssued] = useState<IssuedApiKey | null>(null);
  const active = keys.filter((key) => key.revoked_at === null);

  return (
    <div>
      <header className="flex flex-wrap items-start justify-between gap-x-6 gap-y-4 border-b border-border pb-7">
        <div className="min-w-0">
          <h2 className="text-h3 text-ink">{developer.company}</h2>
          <p className="mt-1 break-all text-small text-secondary">
            {developer.email}
          </p>
        </div>
        <button
          type="button"
          onClick={onSignOut}
          className="inline-flex items-center gap-2 py-2 text-small font-bold text-secondary transition-colors duration-150 hover:text-ink"
        >
          <Icon name="logout" size={17} strokeWidth={2} />
          Sign out
        </button>
      </header>

      {error && (
        <div className="mt-6">
          <Notice tone="error">{error}</Notice>
        </div>
      )}

      {issued && (
        <NewKeyReveal issued={issued} onDismiss={() => setIssued(null)} />
      )}

      {/* A key with nothing to bill cannot book at all — deliveries are
          prepaid, so there is no method that works without this. Said here
          rather than only in the billing panel below, because the reader is
          looking at their keys when they form the belief they are ready. */}
      {methods !== null && methods.length === 0 && active.length > 0 && (
        <div className="mt-6">
          <Notice tone="error">
            This key cannot book anything yet. Deliveries are prepaid by Mobile
            Money and no account is registered, so every booking is refused with
            a 400. Add an account under Billing below.
          </Notice>
        </div>
      )}

      <section className="mt-10">
        <div className="flex flex-wrap items-baseline justify-between gap-3">
          <h2 className="text-h3 text-ink">API keys</h2>
          <p className="text-small text-muted">
            {active.length} active{keys.length > active.length && `, ${keys.length - active.length} revoked`}
          </p>
        </div>

        <CreateKeyForm
          token={token}
          onIssued={(key) => {
            setIssued(key);
            onRefresh();
          }}
        />

        {keys.length === 0 ? (
          <EmptyState
            icon="key"
            title="No keys yet"
            body="Mint one above to start booking deliveries from your own systems. The secret appears once, right here, at that moment."
          />
        ) : (
          <ul className="mt-6 flex flex-col gap-4">
            {keys.map((key) => (
              <KeyCard
                key={key.id}
                apiKey={key}
                token={token}
                onChanged={onRefresh}
              />
            ))}
          </ul>
        )}
      </section>

      <BillingPanel token={token} methods={methods} onChanged={onRefresh} />

      <section className="mt-14">
        <h2 className="text-h3 text-ink">Recent deliveries</h2>
        <p className="mt-1.5 text-small text-secondary">
          Everything booked on this account, across every key.
        </p>

        {deliveries.length === 0 ? (
          <EmptyState
            icon="package"
            title="Nothing booked yet"
            body="Your first POST to /partner/deliveries will show up here, with the status it is currently in."
          />
        ) : (
          <ul className="mt-6 divide-y divide-divider border-y border-border">
            {deliveries.map((delivery) => (
              <li
                key={delivery.id}
                className="flex flex-wrap items-center justify-between gap-x-5 gap-y-2 py-4"
              >
                <div className="min-w-0">
                  <p className="truncate text-body font-semibold text-ink">
                    {delivery.pickup_address} → {delivery.dropoff_address}
                  </p>
                  <p className="mt-1 text-micro text-muted">
                    {formatDate(delivery.created_at)} · {delivery.recipient_name}{" "}
                    · GHS {delivery.total_fare.toFixed(2)}
                  </p>
                </div>
                <StatusChip
                  tone={delivery.status === "delivered" ? "live" : "neutral"}
                >
                  {delivery.status.replace(/_/g, " ")}
                </StatusChip>
              </li>
            ))}
          </ul>
        )}
      </section>

      <p className="mt-12 border-t border-divider pt-6 text-micro text-muted">
        Talking to <code className="font-mono">{API_BASE_URL}</code>
      </p>
    </div>
  );
}

function CreateKeyForm({
  token,
  onIssued,
}: {
  token: string;
  onIssued: (key: IssuedApiKey) => void;
}) {
  const [open, setOpen] = useState(false);
  const [label, setLabel] = useState("");
  const [webhookUrl, setWebhookUrl] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const trimmed = webhookUrl.trim();
      const key = await developerApi.createKey(token, {
        label,
        webhook_url: trimmed === "" ? null : trimmed,
      });
      onIssued(key);
      setLabel("");
      setWebhookUrl("");
      setOpen(false);
    } catch (caught) {
      setError(
        caught instanceof ApiError ? caught.message : "Could not create the key.",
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
          New key
        </Button>
      </div>
    );
  }

  return (
    <form
      onSubmit={submit}
      className="mt-5 flex flex-col gap-5 rounded-card border border-border p-5"
    >
      <Field
        label="Label"
        value={label}
        onChange={setLabel}
        placeholder="Production"
        required
        maxLength={120}
        autoFocus
        hint="For your eyes only — how you'll tell this key from the next one."
      />
      <Field
        label="Callback URL"
        type="url"
        value={webhookUrl}
        onChange={setWebhookUrl}
        placeholder="https://yourserver.example/hooks/okadadrop (optional)"
        hint="Where delivery status events are POSTed. You can add this later."
      />
      {error && <Notice tone="error">{error}</Notice>}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" busy={busy}>
          Create key
        </Button>
        <Button type="button" variant="secondary" onClick={() => setOpen(false)}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

/** The one moment the raw secret exists in a browser. */
function NewKeyReveal({
  issued,
  onDismiss,
}: {
  issued: IssuedApiKey;
  onDismiss: () => void;
}) {
  return (
    <div className="mt-8 rounded-card border border-tint-border bg-tint p-6">
      <h2 className="flex items-center gap-2 text-lead font-extrabold tracking-[-0.02em] text-tint-ink">
        <Icon name="key" size={20} strokeWidth={2.2} />
        {issued.label} is live
      </h2>
      <p className="measure mt-2 text-small leading-[1.65] text-tint-ink">
        Copy the key now and put it in your server&rsquo;s environment. OkadaDrop
        stores only a hash of it — this is the last time it can be shown to
        anyone, including you.
      </p>

      <div className="mt-4">
        <CopyValue value={issued.api_key} label="API key" />
      </div>

      {issued.webhook_secret && (
        <>
          <p className="mt-5 text-small font-extrabold text-tint-ink">
            Webhook signing secret
          </p>
          <div className="mt-2">
            <CopyValue
              value={issued.webhook_secret}
              label="webhook signing secret"
            />
          </div>
        </>
      )}

      <button
        type="button"
        onClick={onDismiss}
        className="mt-5 text-small font-bold text-tint-ink underline underline-offset-2"
      >
        I&rsquo;ve saved it — hide this
      </button>
    </div>
  );
}

function EmptyState({
  icon,
  title,
  body,
}: {
  icon: "key" | "package";
  title: string;
  body: string;
}) {
  return (
    <div className="mt-6 rounded-card border border-dashed border-border px-6 py-10 text-center">
      <Icon
        name={icon}
        size={26}
        strokeWidth={1.6}
        className="mx-auto text-muted"
      />
      <p className="mt-3 text-body font-extrabold text-ink">{title}</p>
      <p className="measure mx-auto mt-1.5 text-small text-secondary">{body}</p>
    </div>
  );
}
