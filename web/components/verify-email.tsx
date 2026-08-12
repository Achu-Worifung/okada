"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { BareShell } from "@/components/app-shell";
import { Icon } from "@/components/icons";
import { ApiError, developerApi, type VerifyAudience } from "@/lib/api";
import { sellerApi } from "@/lib/seller-api";

/**
 * Where a confirmation link lands.
 *
 * One route for both portals. The audience rides in the query string, so the
 * static export needs no dynamic segment and the backend needs no second page
 * to point at.
 *
 * Deliberately session-free. The mail is read wherever the reader keeps their
 * mail — the phone, a different browser, a webmail tab — and asking them to
 * sign in first would strand the majority of them at the one moment the product
 * is asking *them* for something.
 *
 * The shell is the bare mark rather than the site header: this is a moment, not
 * a page of the website, and there is exactly one thing to do next.
 */

type State =
  | { kind: "checking" }
  | { kind: "done"; audience: VerifyAudience }
  | { kind: "failed"; message: string }
  // A dropped connection is not a bad link, and saying so would send someone
  // back to their inbox to hunt for a newer email that doesn't exist. Same
  // distinction the consoles make between OfflineScreen and signed-out.
  | { kind: "unreachable" }
  | { kind: "missing" };

const AUDIENCES: readonly VerifyAudience[] = ["developer", "seller"];

const DESTINATION: Record<
  VerifyAudience,
  { body: string; href: string; cta: string }
> = {
  developer: {
    body: "You can mint API keys now. The secret is shown once, at the moment you create it, and never again.",
    href: "/developers/dashboard/",
    cta: "Open the dashboard",
  },
  seller: {
    body: "You can open your store to customers now. Mark an order ready and we send a rider to collect it.",
    href: "/seller/",
    cta: "Open your dashboard",
  },
};

const confirm = (audience: VerifyAudience, token: string) =>
  audience === "developer"
    ? developerApi.confirmEmail(token)
    : sellerApi.confirmEmail(token);

export function VerifyEmail() {
  const [state, setState] = useState<State>({ kind: "checking" });
  // Strict mode runs an effect twice in development. Confirming is idempotent
  // server-side, so the guard is about not firing two requests, not correctness.
  const started = useRef(false);

  const attempt = useCallback(async () => {
    setState({ kind: "checking" });

    const params = new URLSearchParams(window.location.search);
    const token = params.get("token")?.trim();
    if (!token) {
      setState({ kind: "missing" });
      return;
    }

    // A mail client that rewrites links can drop the audience while keeping the
    // token. Rather than fail on a link that is otherwise perfectly good, try
    // both — the token only ever resolves against the portal that issued it.
    const named = params.get("audience") as VerifyAudience | null;
    const order = named && AUDIENCES.includes(named) ? [named] : AUDIENCES;

    let last: unknown = null;
    for (const audience of order) {
      try {
        await confirm(audience, token);
        setState({ kind: "done", audience });
        return;
      } catch (caught) {
        last = caught;
        // Trying the other portal is only worth it when this one gave a real
        // answer. If we couldn't reach the API at all, the second attempt fails
        // the same way and only delays the truth.
        if (last instanceof ApiError && last.code === "network_error") break;
      }
    }

    if (last instanceof ApiError && last.code === "network_error") {
      setState({ kind: "unreachable" });
      return;
    }
    setState({
      kind: "failed",
      message:
        last instanceof ApiError
          ? last.message
          : "We couldn't confirm this link. Try opening it again from your email.",
    });
  }, []);

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    void attempt();
  }, [attempt]);

  return (
    <BareShell>
      <div className="mx-auto max-w-[32rem] py-16 text-center sm:py-24">
        {state.kind === "checking" && <Checking />}
        {state.kind === "done" && <Done audience={state.audience} />}
        {state.kind === "failed" && <Failed message={state.message} />}
        {state.kind === "unreachable" && <Unreachable onRetry={attempt} />}
        {state.kind === "missing" && (
          <Failed message="This link is missing its confirmation code. Open the full link from your email, or send yourself a new one from your dashboard." />
        )}
      </div>
    </BareShell>
  );
}

/* ------------------------------------------------------------------ states --- */

function Checking() {
  return (
    <>
      <span
        aria-hidden="true"
        className="mx-auto block h-12 w-12 animate-spin rounded-full border-2 border-border border-t-signal motion-reduce:animate-none"
      />
      <p className="mt-5 text-body text-secondary" role="status">
        Confirming your email…
      </p>
    </>
  );
}

function Done({ audience }: { audience: VerifyAudience }) {
  const next = DESTINATION[audience];
  return (
    <div className="animate-[soma-fade-in_320ms_var(--ease-out-quart)] motion-reduce:animate-none">
      {/* The one green mark on the page, and it means exactly what green means
          everywhere else in this system: done, live, go.

          Sized and set to match OfflineScreen, the other full-page state that
          wears the bare shell: h3 rather than the fluid h2, because these two
          are one vocabulary and a 52px display heading over four words of copy
          is a hero, not a confirmation. */}
      <span className="mx-auto grid h-12 w-12 place-items-center rounded-full bg-tint text-signal">
        <Icon name="check" size={24} strokeWidth={2.4} />
      </span>
      <h1 className="mt-4 text-h3 text-ink">Email confirmed</h1>
      <p className="measure mx-auto mt-2 text-body text-secondary">{next.body}</p>
      <a
        href={next.href}
        className="mt-8 inline-flex h-12 items-center justify-center gap-2 rounded-button bg-signal px-6 text-small font-bold text-white shadow-[0_10px_22px_rgba(0,128,72,0.28)] transition-[transform,background-color] duration-200 ease-[var(--ease-out-quart)] hover:bg-[#00693c] active:scale-[0.97]"
      >
        {next.cta}
        <Icon name="arrowRight" size={18} strokeWidth={2.4} />
      </a>
    </div>
  );
}

/**
 * The link is good; the network isn't. Worth its own state and its own button:
 * everything below sends the reader back to their inbox for a fresh link, and
 * there is no fresh link that would fix a dropped connection.
 */
function Unreachable({ onRetry }: { onRetry: () => void }) {
  return (
    <div className="animate-[soma-fade-in_320ms_var(--ease-out-quart)] motion-reduce:animate-none">
      <span className="mx-auto grid h-12 w-12 place-items-center rounded-full bg-soft text-slate">
        <Icon name="signal" size={22} strokeWidth={2} />
      </span>
      <h1 className="mt-4 text-h3 text-ink">Can&rsquo;t reach OkadaDrop</h1>
      <p className="measure mx-auto mt-2 text-body text-secondary">
        Your link is fine — we just couldn&rsquo;t reach the server to confirm
        it. Check your connection and try again.
      </p>
      <button
        type="button"
        onClick={onRetry}
        className="mt-6 inline-flex h-12 items-center justify-center gap-2 rounded-button bg-signal px-6 text-small font-bold text-white shadow-[0_10px_22px_rgba(0,128,72,0.28)] transition-[transform,background-color] duration-200 ease-[var(--ease-out-quart)] hover:bg-[#00693c] active:scale-[0.97]"
      >
        Try again
      </button>
    </div>
  );
}

/**
 * Every way the *link* can fail lands here, and every one of them has the same
 * fix: get a new one. So the page says that, once, instead of ranking expired
 * against already-used against unknown.
 */
function Failed({ message }: { message: string }) {
  return (
    <div className="animate-[soma-fade-in_320ms_var(--ease-out-quart)] motion-reduce:animate-none">
      <span className="mx-auto grid h-12 w-12 place-items-center rounded-full bg-soft text-slate">
        <Icon name="mail" size={24} strokeWidth={2} />
      </span>
      <h1 className="mt-4 text-h3 text-ink">This link didn&rsquo;t work</h1>
      <p className="measure mx-auto mt-2 text-body text-secondary" role="alert">
        {message}
      </p>
      <div className="mt-6 flex flex-wrap justify-center gap-2">
        <a
          href="/seller/"
          className="inline-flex h-12 items-center justify-center rounded-button border border-border px-5 text-small font-bold text-ink transition-colors duration-150 hover:border-slate"
        >
          Seller dashboard
        </a>
        <a
          href="/developers/dashboard/"
          className="inline-flex h-12 items-center justify-center rounded-button border border-border px-5 text-small font-bold text-ink transition-colors duration-150 hover:border-slate"
        >
          Developer dashboard
        </a>
      </div>
      <p className="mt-5 text-micro text-muted">
        Sign in on either one and you can send yourself a fresh link.
      </p>
    </div>
  );
}
