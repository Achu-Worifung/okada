"use client";

/**
 * Asking for a password-reset link.
 *
 * Reachable with no session, on the same fleet subdomain as the login form —
 * `middleware.ts` and `consoleRedirect` both know this path, the same way
 * they already know `/console/login`.
 */

import { useState } from "react";
import Link from "next/link";
import { Button, Field, Notice } from "@/components/ui";
import { ApiError, sessionApi } from "@/lib/fleet-api";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await sessionApi.requestPasswordReset(email);
      setSent(true);
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? caught.message
          : "Couldn't send that just now.",
      );
      setBusy(false);
    }
  }

  if (sent) {
    return (
      <main className="page flex min-h-[100dvh] items-center justify-center py-12">
        <div className="w-full max-w-[26rem] text-center">
          <h1 className="text-h3 text-ink">Check your inbox</h1>
          {/* Deliberately unconditional: whether that address has an account
              here is not something this page may ever confirm or deny. */}
          <p className="mt-2 text-small text-secondary">
            If that address has a console account, a reset link is on its way
            — it works once, for the next 24 hours.
          </p>
          <Link
            href="/console/login"
            className="mt-6 inline-block text-small font-bold text-signal underline underline-offset-2"
          >
            Back to sign in
          </Link>
        </div>
      </main>
    );
  }

  return (
    <main className="page flex min-h-[100dvh] items-center justify-center py-12">
      <div className="w-full max-w-[26rem]">
        <h1 className="text-h3 text-ink">Reset your password</h1>
        <p className="mt-2 text-small text-secondary">
          Enter the email on your console account and we&rsquo;ll send you a
          link.
        </p>

        <form onSubmit={submit} className="mt-7 flex flex-col gap-4">
          {error && <Notice tone="error">{error}</Notice>}

          <Field
            label="Email"
            type="email"
            name="email"
            autoComplete="username"
            required
            value={email}
            onChange={setEmail}
          />

          <Button type="submit" busy={busy}>
            Send reset link
          </Button>
        </form>

        <p className="mt-6 text-micro text-muted">
          <Link
            href="/console/login"
            className="font-bold text-secondary underline underline-offset-2"
          >
            Back to sign in
          </Link>
        </p>
      </div>
    </main>
  );
}
