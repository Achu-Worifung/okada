"use client";

import { useId, useState } from "react";
import { Button, Field, Notice } from "@/components/developers/ui";
import { Icon } from "@/components/icons";
import { ApiError, sellerApi, type SellerAuthResponse } from "@/lib/seller-api";

const MIN_PASSWORD = 10; // matches MIN_PASSWORD_LENGTH in the backend schemas

/** What a seller gets for signing up, in the order they ask about it. */
const PROMISES = [
  {
    icon: "wallet" as const,
    title: "Free to open",
    body: "No setup fee and no monthly cost. Delivery is charged per order, and the customer pays it.",
  },
  {
    icon: "bike" as const,
    title: "We find the rider",
    body: "Mark an order ready and we dispatch a verified okada rider to collect it. You never arrange delivery.",
  },
  {
    icon: "shield" as const,
    title: "Cash or Mobile Money",
    body: "Customers pay however they pay. Every order shows you what's been settled and what to collect.",
  },
];

/**
 * Sign in, or create a seller account.
 *
 * `initialMode` matters more than it looks: a returning seller whose session
 * expired was being shown the *sign-up* form, which reads as "your account is
 * gone". The console knows whether there was a token, and says so.
 */
export function SellerAuthPanel({
  initialMode = "signup",
  onAuthenticated,
}: {
  initialMode?: "signup" | "signin";
  onAuthenticated: (auth: SellerAuthResponse) => void;
}) {
  const [mode, setMode] = useState<"signup" | "signin">(initialMode);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [reveal, setReveal] = useState(false);
  const [storeName, setStoreName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const panelId = useId();
  const signup = mode === "signup";
  const tabs = [
    { value: "signup" as const, label: "Create store" },
    { value: "signin" as const, label: "Sign in" },
  ];

  function onTabKeyDown(event: React.KeyboardEvent<HTMLButtonElement>) {
    const keys = ["ArrowRight", "ArrowLeft", "Home", "End"];
    if (!keys.includes(event.key)) return;
    event.preventDefault();
    const index = tabs.findIndex((t) => t.value === mode);
    const next =
      event.key === "Home"
        ? 0
        : event.key === "End"
          ? tabs.length - 1
          : (index + (event.key === "ArrowRight" ? 1 : tabs.length - 1)) %
            tabs.length;
    setMode(tabs[next].value);
    setError(null);
    (
      event.currentTarget.parentElement?.children[next] as HTMLElement | undefined
    )?.focus();
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);

    if (signup && storeName.trim() === "") {
      setError("Give your store a name — it's what customers see in the shop.");
      return;
    }
    if (signup && password.length < MIN_PASSWORD) {
      setError(`Choose a password of at least ${MIN_PASSWORD} characters.`);
      return;
    }

    setBusy(true);
    try {
      const auth = signup
        ? await sellerApi.register({ email, password, store_name: storeName })
        : await sellerApi.login({ email, password });
      onAuthenticated(auth);
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? caught.message
          : "Something went wrong. Try again.",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid gap-x-14 gap-y-10 lg:grid-cols-[minmax(0,26rem)_minmax(0,1fr)] lg:items-start">
      <div className="w-full">
        <div
          role="tablist"
          aria-label="Sign up or sign in"
          className="grid grid-cols-2 gap-1 rounded-field bg-soft p-1"
        >
          {tabs.map((tab) => {
            const selected = mode === tab.value;
            return (
              <button
                key={tab.value}
                id={`${panelId}-tab-${tab.value}`}
                role="tab"
                type="button"
                aria-selected={selected}
                aria-controls={`${panelId}-panel`}
                tabIndex={selected ? 0 : -1}
                onKeyDown={onTabKeyDown}
                onClick={() => {
                  setMode(tab.value);
                  setError(null);
                }}
                className={`h-11 rounded-[10px] text-small font-bold transition-colors duration-150 ${
                  selected
                    ? "bg-surface text-ink"
                    : "text-secondary hover:text-ink"
                }`}
              >
                {tab.label}
              </button>
            );
          })}
        </div>

        <form
          id={`${panelId}-panel`}
          role="tabpanel"
          aria-labelledby={`${panelId}-tab-${mode}`}
          onSubmit={submit}
          className="mt-6 flex flex-col gap-5"
        >
          {signup && (
            <Field
              label="Store name"
              value={storeName}
              onChange={setStoreName}
              placeholder="Ama's Kitchen"
              required
              maxLength={120}
              hint="Shown to customers browsing the shop. You can change it later."
            />
          )}

          <Field
            label="Email"
            type="email"
            value={email}
            onChange={setEmail}
            placeholder="you@yourstore.gh"
            autoComplete="email"
            required
            maxLength={255}
          />

          <div>
            <div className="flex items-baseline justify-between gap-3">
              {/* The real, programmatic label is Field's own, kept off-screen
                  below. This is its visible twin, sitting on the toggle's row —
                  hidden from assistive tech so the field isn't announced twice. */}
              <span
                aria-hidden="true"
                className="text-small font-bold tracking-[-0.01em] text-ink"
              >
                Password
              </span>
              <button
                type="button"
                onClick={() => setReveal((r) => !r)}
                aria-pressed={reveal}
                className="text-micro font-bold text-secondary transition-colors duration-150 hover:text-ink"
              >
                {reveal ? "Hide" : "Show"}
              </button>
            </div>
            {/* Field owns the label/id pairing, so the visible label above is
                the toggle's row and this one is the real one, kept off-screen
                rather than duplicated on screen. */}
            <div className="[&_label]:sr-only">
              <Field
                label="Password"
                type={reveal ? "text" : "password"}
                value={password}
                onChange={setPassword}
                placeholder={signup ? "At least 10 characters" : "Your password"}
                autoComplete={signup ? "new-password" : "current-password"}
                required
                maxLength={200}
              />
            </div>
            {!signup && (
              <p className="mt-1.5 text-micro text-muted">
                Forgotten it?{" "}
                <a
                  href="/contact#support"
                  className="font-semibold text-secondary underline decoration-border underline-offset-2 transition-colors duration-150 hover:text-ink hover:decoration-slate"
                >
                  Message support
                </a>{" "}
                and we&rsquo;ll get you back in — there&rsquo;s no automatic
                reset yet.
              </p>
            )}
          </div>

          {error && <Notice tone="error">{error}</Notice>}

          <Button type="submit" busy={busy} className="w-full">
            {signup ? "Create store" : "Sign in"}
          </Button>
        </form>

        <p className="mt-5 text-micro leading-[1.6] text-muted">
          {signup ? (
            <>
              By creating a store you agree to our{" "}
              <a
                href="/terms"
                className="font-semibold text-secondary underline decoration-border underline-offset-2 transition-colors duration-150 hover:text-ink hover:decoration-slate"
              >
                Terms of Service
              </a>
              .
            </>
          ) : (
            "Signed-in sessions last 30 days on this device."
          )}
        </p>
      </div>

      {/* Answers the question the form doesn't: why would I put my business on
          this? Three lines, not a landing page — the seller is here to sign in,
          and the ones who need convincing are the ones who arrived cold. */}
      <div className="lg:pt-2">
        <h2 className="text-h3 text-ink">Sell it. We&rsquo;ll move it.</h2>
        <ul className="mt-6 flex flex-col gap-6">
          {PROMISES.map((promise) => (
            <li key={promise.title} className="flex gap-4">
              <span className="grid h-10 w-10 flex-none place-items-center rounded-full bg-soft text-slate">
                <Icon name={promise.icon} size={19} strokeWidth={2} />
              </span>
              <div className="min-w-0">
                <p className="text-small font-bold text-ink">{promise.title}</p>
                <p className="measure mt-1 text-small text-secondary">
                  {promise.body}
                </p>
              </div>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
