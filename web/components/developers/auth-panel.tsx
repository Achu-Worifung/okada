"use client";

import { useState } from "react";
import { Button, Field, Notice } from "@/components/developers/ui";
import { ApiError, developerApi, type AuthResponse } from "@/lib/api";

const MIN_PASSWORD = 10; // matches MIN_PASSWORD_LENGTH in the backend schemas

/**
 * Sign in, or create an account. One panel with two modes rather than two
 * routes: the overwhelming majority of visitors here are signing up, and
 * anyone who already has an account is one click from the right form.
 */
export function AuthPanel({
  onAuthenticated,
}: {
  onAuthenticated: (auth: AuthResponse) => void;
}) {
  const [mode, setMode] = useState<"signup" | "signin">("signup");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [company, setCompany] = useState("");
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
        ? await developerApi.register({ email, password, company })
        : await developerApi.login({ email, password });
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
            {value === "signup" ? "Create account" : "Sign in"}
          </button>
        ))}
      </div>

      <form onSubmit={submit} className="mt-6 flex flex-col gap-5">
        {signup && (
          <Field
            label="Business name"
            value={company}
            onChange={setCompany}
            placeholder="Acme Shop"
            autoComplete="organization"
            required
            maxLength={120}
            hint="Shown to riders on the deliveries you book."
          />
        )}

        <Field
          label="Email"
          type="email"
          value={email}
          onChange={setEmail}
          placeholder="you@yourcompany.gh"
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
          {signup ? "Create account" : "Sign in"}
        </Button>
      </form>

      <p className="mt-5 text-micro leading-[1.6] text-muted">
        {signup
          ? "Creating an account is free. You are only charged for deliveries you actually book."
          : "Signed in sessions last 30 days on this device."}
      </p>
    </div>
  );
}
