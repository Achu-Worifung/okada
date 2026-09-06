"use client";

/**
 * Signing in to a fleet's console.
 *
 * One form, not the developer portal's signup/signin tablist: a dispatcher
 * does not create their own account. An owner invites them (Slice 5's
 * `/fleet/members`), and offering "create account" here would invite a rider
 * or a customer who found the subdomain to make one — a fleet's console is not
 * a place anybody self-serves into.
 *
 * It renders **inside the branded layout**, so the page wears the fleet's
 * colours and name before anyone has signed in. That costs nothing — the
 * branding endpoint is public by design (Slice 5) — and it is the right first
 * impression for a white-labelled product: a dispatcher opening
 * `acme.<domain>` should see Acme, not us.
 *
 * The password never reaches this component's own network code. It goes to
 * `POST /api/session`, a route handler on our own origin, which exchanges it
 * for an opaque token and puts that in an httpOnly cookie the browser attaches
 * from then on. Nothing usable is ever readable from JavaScript here.
 */

import { Suspense, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Button, Field, Notice } from "@/components/ui";
import { ApiError, sessionApi } from "@/lib/fleet-api";
import { safeNext } from "@/lib/console-session";

export default function LoginPage() {
  return (
    // `useSearchParams` needs a boundary; the fallback is the same form minus
    // the redirect it has not read yet, so nothing moves when it resolves.
    <Suspense fallback={<LoginForm next="/console/board" />}>
      <LoginWithNext />
    </Suspense>
  );
}

function LoginWithNext() {
  const params = useSearchParams();
  return <LoginForm next={safeNext(params.get("next"))} />;
}

function LoginForm({ next }: { next: string }) {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await sessionApi.signIn(email, password);
      // `replace`, not `push`: the login page is not somewhere the back button
      // should return a signed-in dispatcher to.
      router.replace(next);
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? caught.message
          : "Could not sign you in just now.",
      );
      setBusy(false);
    }
  }

  return (
    <main className="page flex min-h-[100dvh] items-center justify-center py-12">
      <div className="w-full max-w-[26rem]">
        <h1 className="text-h3 text-ink">Sign in</h1>
        <p className="mt-2 text-small text-secondary">
          The dispatch console for your fleet.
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
          <Field
            label="Password"
            type="password"
            name="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={setPassword}
          />

          <div className="flex justify-end">
            <Link
              href="/console/forgot-password"
              className="text-micro font-bold text-secondary underline underline-offset-2 hover:text-ink"
            >
              Forgot your password?
            </Link>
          </div>

          <Button type="submit" busy={busy}>
            Sign in
          </Button>
        </form>

        <p className="mt-6 text-micro text-muted">
          No account? Your fleet&rsquo;s owner invites you from the Team page.
        </p>
      </div>
    </main>
  );
}
