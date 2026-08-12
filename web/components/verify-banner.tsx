"use client";

import { useState } from "react";
import { Notice, QuietButton } from "@/components/developers/ui";
import { ApiError, type VerificationSent } from "@/lib/api";

/**
 * "Confirm your email" — the standing notice above both consoles.
 *
 * One component for the seller dashboard and the developer dashboard because
 * the state is identical; only the sentence naming what is still locked
 * differs, and that is a prop.
 *
 * Deliberately **not** a modal and not a wall. An unconfirmed account can do
 * almost everything: set a pickup point, add a catalog, register billing, read
 * the docs. Exactly one action on each side waits for the link, and this says
 * which. Blocking the whole dashboard on an email that may take a minute to
 * land is how you lose someone in the first thirty seconds.
 *
 * It stays `info` rather than turning green on send: the address still isn't
 * confirmed, and a success tone at that moment claims otherwise. What changes
 * is the sentence — and, for anyone not looking at it, a live region.
 */
export function VerifyEmailBanner({
  email,
  gated,
  onResend,
}: {
  email: string;
  /** What is waiting on the link, in the reader's own words: "before you can
   *  mint an API key", "before you can open the store to customers". */
  gated: string;
  onResend: () => Promise<VerificationSent>;
}) {
  const [sent, setSent] = useState<VerificationSent | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function resend() {
    setError(null);
    setBusy(true);
    try {
      setSent(await onResend());
    } catch (caught) {
      // A 429 here is the per-account cooldown, and its message already says
      // how long to wait — which is more useful than anything generic.
      setError(
        caught instanceof ApiError
          ? caught.message
          : "Couldn't send the link. Try again in a moment.",
      );
      setSent(null);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mb-6">
      <Notice
        tone="info"
        icon="mail"
        action={
          <QuietButton onClick={resend} busy={busy}>
            {sent ? "Send again" : "Resend link"}
          </QuietButton>
        }
      >
        {sent ? (
          <>
            Link sent to <Address value={sent.email} />. It works for{" "}
            {sent.expires_in_hours} hours — check your spam folder if it
            hasn&rsquo;t arrived.
          </>
        ) : (
          <>
            Confirm your email {gated}. We sent a link to{" "}
            <Address value={email} />.
          </>
        )}
      </Notice>

      {/* The notice itself is static instruction, so it carries no role and a
          reader would never hear it change. This is the announcement. */}
      <p className="sr-only" role="status">
        {busy
          ? "Sending the confirmation link."
          : sent
            ? `Confirmation link sent to ${sent.email}.`
            : ""}
      </p>

      {error && (
        <div className="mt-2">
          <Notice tone="error">{error}</Notice>
        </div>
      )}
    </div>
  );
}

/** An address inside a sentence: emphasised by weight, never by a second hue,
 *  and never broken mid-word on a narrow screen. */
function Address({ value }: { value: string }) {
  return (
    <span className="font-extrabold text-ink [overflow-wrap:anywhere]">
      {value}
    </span>
  );
}
