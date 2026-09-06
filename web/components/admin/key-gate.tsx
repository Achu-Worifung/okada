"use client";

import { useState } from "react";
import { Button, Field, Notice } from "@/components/ui";
import { Icon } from "@/components/icons";
import { ApiError, adminApi } from "@/lib/admin-api";

/**
 * The console's front door. There is no admin *account* — the whole surface is
 * gated by the shared `X-Admin-Key` secret — so this verifies the key by making
 * one real request (`/admin/tenants`, the one endpoint that answers
 * platform-wide with no fleet chosen) before letting the operator in, rather
 * than storing an unverified string and failing on every panel.
 */
export function KeyGate({ onUnlocked }: { onUnlocked: (key: string) => void }) {
  const [key, setKey] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    const trimmed = key.trim();
    if (!trimmed) {
      setError("Enter your admin key.");
      return;
    }
    setBusy(true);
    try {
      await adminApi.tenants(trimmed); // 403 → the key is wrong
      onUnlocked(trimmed);
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 403) {
        setError("That key was not accepted. Check it and try again.");
      } else {
        setError(
          caught instanceof ApiError
            ? caught.message
            : "Something went wrong. Try again.",
        );
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto w-full max-w-[26rem] py-10">
      <div className="mb-6 flex flex-col items-center text-center">
        <span className="grid h-12 w-12 place-items-center rounded-field bg-tint text-tint-ink">
          <Icon name="shield" size={24} strokeWidth={2} />
        </span>
        <h1 className="mt-4 text-h3 text-ink">Admin console</h1>
        <p className="measure mt-1.5 text-small text-secondary">
          The Fleet OS platform console. Enter the admin key to provision and
          bill fleets, or switch into one to support their operation.
        </p>
      </div>

      <form onSubmit={submit} className="flex flex-col gap-5">
        <Field
          label="Admin key"
          type="password"
          value={key}
          onChange={setKey}
          placeholder="Your X-Admin-Key secret"
          autoComplete="off"
          autoFocus
          hint="Held only in this browser and sent straight to the API."
        />
        {error && <Notice tone="error">{error}</Notice>}
        <Button type="submit" busy={busy} className="w-full">
          Unlock console
        </Button>
      </form>
    </div>
  );
}
