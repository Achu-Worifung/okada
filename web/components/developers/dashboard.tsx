"use client";

import { useCallback, useEffect, useState } from "react";
import {
  AppShell,
  BootScreen,
  OfflineScreen,
  type ShellLink,
  type ShellTab,
} from "@/components/app-shell";
import { AuthPanel } from "@/components/developers/auth-panel";
import { BillingPanel } from "@/components/developers/billing-panel";
import { ConsoleShell } from "@/components/developers/console-shell";
import { KeyCard } from "@/components/developers/key-card";
import {
  Button,
  CopyValue,
  Field,
  Notice,
  QuietButton,
  StatusChip,
  formatDate,
} from "@/components/developers/ui";
import { Icon } from "@/components/icons";
import { VerifyEmailBanner } from "@/components/verify-banner";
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

const TABS = [
  { id: "keys", label: "Keys", icon: "key" },
  { id: "billing", label: "Billing", icon: "wallet" },
  { id: "deliveries", label: "Deliveries", icon: "package" },
] as const satisfies readonly ShellTab<string>[];

/** Where a partner wants to go from the account menu. */
const LINKS: readonly ShellLink[] = [
  { href: "/developers", label: "Documentation", icon: "code" },
  { href: "/contact#support", label: "Get help", icon: "phone" },
];

type Tab = (typeof TABS)[number]["id"];

const isTab = (value: string): value is Tab =>
  TABS.some((tab) => tab.id === value);

/**
 * The developer dashboard.
 *
 * Entirely client-side: the token lives in this browser and every request goes
 * straight to the OkadaDrop API, so the Next server never sees a credential and this
 * page can be served as static HTML like the rest of the site.
 *
 * Like the seller console it wears two shells. Signed out it is a page of the
 * website — someone deciding whether to build on this, who wants the docs nav.
 * Signed in it is a tool, and the marketing chrome is four bands of scrolling
 * between a partner and the key they came to mint. See {@link AppShell}.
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
  // A session that existed and couldn't be checked is not a signed-out
  // developer. Keeping the two apart is what stops a dropped connection from
  // showing a working partner a "create an account" form.
  const [offline, setOffline] = useState(false);
  const [hadSession, setHadSession] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("keys");

  const signOut = useCallback(() => {
    writeToken(null);
    setToken(null);
    setDeveloper(null);
    setKeys([]);
    setMethods(null);
    setDeliveries([]);
    setOffline(false);
    setHadSession(true);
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
  const load = useCallback(async (active: string) => {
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
  }, []);

  const restore = useCallback(
    (stored: string) => {
      setRestoring(true);
      setOffline(false);
      load(stored)
        .then(() => setToken(stored))
        .catch((caught) => {
          if (caught instanceof ApiError && caught.isUnauthorized) {
            writeToken(null);
            setError(
              "Your session expired. Sign in again to pick up where you left off.",
            );
          } else if (
            caught instanceof ApiError &&
            caught.code === "network_error"
          ) {
            // The token is still good — keep it, and say what is actually wrong.
            setOffline(true);
          } else {
            setError(
              caught instanceof ApiError
                ? caught.message
                : "Couldn't open your dashboard. Try again.",
            );
          }
        })
        .finally(() => setRestoring(false));
    },
    [load],
  );

  useEffect(() => {
    const stored = readToken();
    if (!stored) {
      setRestoring(false);
      return;
    }
    setHadSession(true);
    restore(stored);
  }, [restore]);

  // Deep-linkable and refresh-safe. A hash rather than a query string because
  // this site is a static export with no router on the other end.
  //
  // The listener matters as much as the initial read: changing only the hash is
  // a *same-document* navigation, so nothing remounts. Without it, following a
  // `#billing` link from elsewhere on the page — or typing one into the address
  // bar — changes the URL and leaves the tab where it was.
  useEffect(() => {
    const apply = () => {
      const fromHash = window.location.hash.replace("#", "");
      if (isTab(fromHash)) setTab(fromHash);
    };
    apply();
    window.addEventListener("hashchange", apply);
    return () => window.removeEventListener("hashchange", apply);
  }, []);

  const selectTab = useCallback((next: Tab) => {
    setTab(next);
    window.history.replaceState(null, "", `#${next}`);
    // Landing halfway down the previous panel is disorienting when the panels
    // are different lengths.
    window.scrollTo({ top: 0, behavior: "smooth" });
  }, []);

  // The confirmation link opens in another tab — usually the mail client's —
  // and this one has no way to hear about it. Re-ask on the way back, and only
  // while the answer can still change: otherwise a partner who has just
  // confirmed returns to a dashboard still telling them to confirm.
  useEffect(() => {
    if (!token || developer === null || developer.email_verified) return;
    const recheck = () => {
      if (document.visibilityState !== "visible") return;
      developerApi.me(token).then(setDeveloper).catch(() => {});
    };
    document.addEventListener("visibilitychange", recheck);
    window.addEventListener("focus", recheck);
    return () => {
      document.removeEventListener("visibilitychange", recheck);
      window.removeEventListener("focus", recheck);
    };
  }, [token, developer]);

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
    setOffline(false);
    // Pull keys, billing and activity for the freshly signed-in session.
    load(auth.access_token).catch(() => {});
  }

  if (restoring) return <BootScreen label="Opening your account…" />;

  if (offline) {
    return (
      <OfflineScreen
        onRetry={() => {
          const stored = readToken();
          if (stored) restore(stored);
          else setOffline(false);
        }}
        onSignOut={signOut}
      />
    );
  }

  // Signed out: still a page of the website, and deliberately so — this reader
  // is deciding whether to build on the API, and the docs nav is what they want.
  if (!token || !developer) {
    return (
      <ConsoleShell
        title="Your developer account"
        intro="Mint the keys your servers authenticate with, register the Mobile Money account fares come off, and see everything you've booked. No approval step — confirm your email and you can be making live API calls in a minute."
        eyebrow={{ icon: "key", label: "Developer account" }}
        back={{ href: "/developers", label: "Documentation" }}
      >
        {error && (
          <div className="mx-auto mb-6 max-w-[26rem]">
            <Notice tone="error">{error}</Notice>
          </div>
        )}
        <AuthPanel
          initialMode={hadSession ? "signin" : "signup"}
          onAuthenticated={onAuthenticated}
        />
      </ConsoleShell>
    );
  }

  return (
    <SignedIn
      developer={developer}
      token={token}
      keys={keys}
      methods={methods}
      deliveries={deliveries}
      tab={tab}
      onSelectTab={selectTab}
      error={error}
      onError={setError}
      onRefresh={refresh}
      onSignOut={signOut}
    />
  );
}

/* ----------------------------------------------------------- signed in --- */

function SignedIn({
  developer,
  token,
  keys,
  methods,
  deliveries,
  tab,
  onSelectTab,
  error,
  onError,
  onRefresh,
  onSignOut,
}: {
  developer: Developer;
  token: string;
  keys: ApiKey[];
  methods: PaymentMethod[] | null;
  deliveries: Delivery[];
  tab: Tab;
  onSelectTab: (tab: Tab) => void;
  error: string | null;
  onError: (message: string | null) => void;
  onRefresh: () => void;
  onSignOut: () => void;
}) {
  const [issued, setIssued] = useState<IssuedApiKey | null>(null);
  const active = keys.filter((key) => key.revoked_at === null);

  /**
   * The one thing a partner needs to know from any tab: can this account book
   * a delivery right now? A key alone can't — deliveries are prepaid, so a key
   * with no Mobile Money account behind it is refused with a 400.
   *
   * `methods === null` means the billing fetch failed, so we don't know. No
   * chip then: a wrong "Live" is worse than a missing one, and the Billing tab
   * says outright that it couldn't ask.
   */
  const status =
    methods === null
      ? undefined
      : active.length > 0 && methods.length > 0
        ? ({ tone: "live", label: "Live" } as const)
        : ({ tone: "neutral", label: "Setup needed" } as const);

  return (
    <AppShell
      title={developer.company}
      status={status}
      email={developer.email}
      accountNote={API_BASE_URL}
      links={LINKS}
      tabs={TABS}
      current={tab}
      onSelect={onSelectTab}
      onSignOut={onSignOut}
    >
      {!developer.email_verified && (
        <VerifyEmailBanner
          email={developer.email}
          gated="before you can mint an API key"
          onResend={() => developerApi.resendVerification(token)}
        />
      )}

      {error && (
        <div className="mb-6">
          <Notice
            tone="error"
            action={
              <QuietButton tone="danger" onClick={() => onError(null)}>
                Dismiss
              </QuietButton>
            }
          >
            {error}
          </Notice>
        </div>
      )}

      {tab === "keys" && (
        <KeysPanel
          token={token}
          keys={keys}
          active={active}
          methods={methods}
          verified={developer.email_verified}
          issued={issued}
          onIssued={setIssued}
          onRefresh={onRefresh}
          onGoToBilling={() => onSelectTab("billing")}
        />
      )}
      {tab === "billing" && (
        <BillingPanel token={token} methods={methods} onChanged={onRefresh} />
      )}
      {tab === "deliveries" && <DeliveriesPanel deliveries={deliveries} />}
    </AppShell>
  );
}

/* ---------------------------------------------------------------- keys --- */

function KeysPanel({
  token,
  keys,
  active,
  methods,
  verified,
  issued,
  onIssued,
  onRefresh,
  onGoToBilling,
}: {
  token: string;
  keys: ApiKey[];
  active: ApiKey[];
  methods: PaymentMethod[] | null;
  /** Minting is gated on a confirmed address — see VerifyEmailBanner. */
  verified: boolean;
  issued: IssuedApiKey | null;
  onIssued: (key: IssuedApiKey | null) => void;
  onRefresh: () => void;
  onGoToBilling: () => void;
}) {
  return (
    <section>
      <div className="flex flex-wrap items-baseline justify-between gap-3">
        <h2 className="text-heading text-ink">API keys</h2>
        <p className="text-small text-muted">
          {active.length} active
          {keys.length > active.length &&
            `, ${keys.length - active.length} revoked`}
        </p>
      </div>
      <p className="measure mt-1.5 text-small text-secondary">
        The keys your servers authenticate with. The secret is shown once, at the
        moment it is minted, and never again.
      </p>

      {issued && (
        <NewKeyReveal issued={issued} onDismiss={() => onIssued(null)} />
      )}

      {/* A key with nothing to bill cannot book at all — deliveries are
          prepaid, so there is no method that works without this. Said here
          rather than only on the Billing tab, because the reader is looking at
          their keys when they form the belief they are ready, and Billing is
          now a tab away rather than the next thing down the page. */}
      {methods !== null && methods.length === 0 && active.length > 0 && (
        <div className="mt-6">
          <Notice
            tone="error"
            action={
              <QuietButton tone="danger" onClick={onGoToBilling}>
                Add an account
              </QuietButton>
            }
          >
            This key cannot book anything yet. Deliveries are prepaid by Mobile
            Money and no account is registered, so every booking is refused with
            a 400.
          </Notice>
        </div>
      )}

      <CreateKeyForm
        token={token}
        verified={verified}
        onIssued={(key) => {
          onIssued(key);
          onRefresh();
        }}
      />

      {keys.length === 0 ? (
        <EmptyState
          icon="key"
          title="No keys yet"
          body={
            verified
              ? "Mint one above to start booking deliveries from your own systems. The secret appears once, right here, at that moment."
              : "Confirm your email and you can mint your first key here. The secret appears once, at that moment, and never again."
          }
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
  );
}

function CreateKeyForm({
  token,
  verified,
  onIssued,
}: {
  token: string;
  verified: boolean;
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
    // Inert rather than absent while the address is unconfirmed: a button that
    // vanishes leaves the reader wondering whether keys exist at all, and one
    // that submits into a 403 wastes the trip. Disabled says what it *would*
    // do; the line beside it says what it's waiting on, because a disabled
    // button can't carry a tooltip (no pointer events) and the banner is a
    // scroll away by the time someone reaches for this.
    return (
      <div className="mt-5 flex flex-wrap items-center gap-x-3 gap-y-2">
        <Button onClick={() => setOpen(true)} disabled={!verified}>
          <Icon name="plus" size={18} strokeWidth={2.4} />
          New key
        </Button>
        {!verified && (
          <p className="text-small text-secondary">
            Confirm your email first.
          </p>
        )}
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
    <div className="mt-6 rounded-card border border-tint-border bg-tint p-6">
      <h3 className="flex items-center gap-2 text-lead font-extrabold tracking-[-0.02em] text-tint-ink">
        <Icon name="key" size={20} strokeWidth={2.2} />
        {issued.label} is live
      </h3>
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
        className="mt-5 inline-flex h-11 items-center text-small font-bold text-tint-ink underline underline-offset-2"
      >
        I&rsquo;ve saved it — hide this
      </button>
    </div>
  );
}

/* ---------------------------------------------------------- deliveries --- */

function DeliveriesPanel({ deliveries }: { deliveries: Delivery[] }) {
  return (
    <section>
      <h2 className="text-heading text-ink">Recent deliveries</h2>
      <p className="measure mt-1.5 text-small text-secondary">
        Everything booked on this account, across every key. The ten most recent.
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
                  {formatDate(delivery.created_at)} · {delivery.recipient_name} ·
                  GHS {delivery.total_fare.toFixed(2)}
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
