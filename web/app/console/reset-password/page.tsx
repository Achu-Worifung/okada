"use client";

/**
 * Spending a password-reset link and choosing a new password.
 *
 * Reachable with no session — the link is opened wherever the mail was read,
 * routinely not the browser that asked for it — and, unlike the other
 * sign-in-adjacent pages, deliberately *not* bounced away from a signed-in
 * browser either: see `CONSOLE_RESET_PASSWORD`'s own comment in
 * `lib/console-session.ts`. On success this signs in and lands on the board,
 * the same way completing sign-in does.
 */

import { Suspense, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { Button, Field, Notice } from "@/components/ui";
import { ApiError, sessionApi } from "@/lib/fleet-api";
import { CONSOLE_HOME } from "@/lib/console-session";

const MIN_LENGTH = 10;

export default function ResetPasswordPage() {
  return (
    // `useSearchParams` needs a boundary; the fallback renders the same "no
    // token" state the real read would show before it resolves, so nothing
    // moves once it does.
    <Suspense fallback={<ResetPasswordForm token={null} />}>
      <ResetPasswordWithToken />
    </Suspense>
  );
}

function ResetPasswordWithToken() {
  const params = useSearchParams();
  return <ResetPasswordForm token={params.get("token")} />;
}

function ResetPasswordForm({ token }: { token: string | null }) {
  const router = useRouter();
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const mismatch = confirm.length > 0 && password !== confirm;
  const ready =
    token !== null && password.length >= MIN_LENGTH && password === confirm;

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!token || !ready) return;
    setBusy(true);
    setError(null);
    try {
      await sessionApi.confirmPasswordReset(token, password);
      // `replace`, not `push`: this page is not somewhere the back button
      // should return a signed-in dispatcher to.
      router.replace(CONSOLE_HOME);
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? caught.message
          : "Couldn't reset your password just now.",
      );
      setBusy(false);
    }
  }

  if (token === null) {
    return (
      <main className="page flex min-h-[100dvh] items-center justify-center py-12">
        <div className="w-full max-w-[26rem] text-center">
          <Notice tone="error">
            That reset link is missing its token. Ask for a new one from the
            sign-in page.
          </Notice>
        </div>
      </main>
    );
  }

  return (
    <main className="page flex min-h-[100dvh] items-center justify-center py-12">
      <div className="w-full max-w-[26rem]">
        <h1 className="text-h3 text-ink">Choose a new password</h1>
        <p className="mt-2 text-small text-secondary">
          At least {MIN_LENGTH} characters. Every other session on this
          account signs out the moment this one is set.
        </p>

        <form onSubmit={submit} className="mt-7 flex flex-col gap-4">
          {error && <Notice tone="error">{error}</Notice>}

          <Field
            label="New password"
            type="password"
            name="new-password"
            autoComplete="new-password"
            required
            minLength={MIN_LENGTH}
            value={password}
            onChange={setPassword}
          />
          <Field
            label="Confirm password"
            type="password"
            name="confirm-password"
            autoComplete="new-password"
            required
            value={confirm}
            onChange={setConfirm}
          />
          {mismatch && (
            <p className="text-micro font-semibold text-[#a3211e]">
              Passwords don&rsquo;t match.
            </p>
          )}

          <Button type="submit" busy={busy} disabled={!ready}>
            Set new password
          </Button>
        </form>
      </div>
    </main>
  );
}
