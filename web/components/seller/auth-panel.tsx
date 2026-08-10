"use client";

import { useState } from "react";
import { Button, Field, Notice } from "@/components/developers/ui";
import { ApiError, sellerApi, type SellerAuthResponse } from "@/lib/seller-api";

const MIN_PASSWORD = 10; // matches MIN_PASSWORD_LENGTH in the backend schemas

/**
 * Sign in, or create a seller account. One panel, two modes — the same shape as
 * the developer portal's auth panel.
 */
export function SellerAuthPanel({
  onAuthenticated,
}: {
  onAuthenticated: (auth: SellerAuthResponse) => void;
}) {
  const [mode, setMode] = useState<"signup" | "signin">("signup");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [storeName, setStoreName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const signup = mode === "signup";

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);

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
    <div className="mx-auto w-full max-w-[26rem]">
      <div
        role="tablist"
        aria-label="Sign up or sign in"
        className="grid grid-cols-2 gap-1 rounded-field bg-soft p-1"
      >
        {(["signup", "signin"] as const).map((value) => (
          <button
            key={value}
            role="tab"
            type="button"
            aria-selected={mode === value}
            onClick={() => {
              setMode(value);
              setError(null);
            }}
            className={`h-10 rounded-[10px] text-small font-bold transition-colors duration-150 ${
              mode === value
                ? "bg-surface text-ink"
                : "text-secondary hover:text-ink"
            }`}
          >
            {value === "signup" ? "Create store" : "Sign in"}
          </button>
        ))}
      </div>

      <form onSubmit={submit} className="mt-6 flex flex-col gap-5">
        {signup && (
          <Field
            label="Store name"
            value={storeName}
            onChange={setStoreName}
            placeholder="Ama's Kitchen"
            required
            maxLength={120}
            hint="Shown to customers browsing the shop."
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

        <Field
          label="Password"
          type="password"
          value={password}
          onChange={setPassword}
          placeholder={signup ? "Create a strong password" : "Your password"}
          autoComplete={signup ? "new-password" : "current-password"}
          required
          maxLength={200}
          hint={signup ? `At least ${MIN_PASSWORD} characters.` : undefined}
        />

        {error && <Notice tone="error">{error}</Notice>}

        <Button type="submit" busy={busy} className="w-full">
          {signup ? "Create store" : "Sign in"}
        </Button>
      </form>

      <p className="mt-5 text-micro leading-[1.6] text-muted">
        {signup
          ? "Creating a store is free. Add your items, open for orders, and we handle finding a rider for every delivery."
          : "Signed in sessions last 30 days on this device."}
      </p>
    </div>
  );
}
