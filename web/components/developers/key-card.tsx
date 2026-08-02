"use client";

import { useState } from "react";
import {
  Button,
  CopyValue,
  Field,
  Notice,
  StatusChip,
  formatDate,
} from "@/components/developers/ui";
import { Icon } from "@/components/icons";
import { ApiError, developerApi, type ApiKey } from "@/lib/api";

/**
 * One API key: what it is, when it was last used, where its callbacks go, and
 * the two destructive-ish actions available on it.
 *
 * Revoking is a two-step inline confirm rather than a `confirm()` dialog —
 * revocation is instant and irreversible, so it should cost a deliberate second
 * click, but it shouldn't hijack the browser to ask.
 */
export function KeyCard({
  apiKey,
  token,
  onChanged,
}: {
  apiKey: ApiKey;
  token: string;
  onChanged: () => void;
}) {
  const [editingWebhook, setEditingWebhook] = useState(false);
  const [webhookUrl, setWebhookUrl] = useState(apiKey.webhook_url ?? "");
  const [freshSecret, setFreshSecret] = useState<string | null>(null);
  const [confirmingRevoke, setConfirmingRevoke] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const revoked = apiKey.revoked_at !== null;

  async function saveWebhook(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const trimmed = webhookUrl.trim();
      const config = await developerApi.setWebhook(
        token,
        apiKey.id,
        trimmed === "" ? null : trimmed,
      );
      setFreshSecret(config.webhook_secret);
      setEditingWebhook(false);
      onChanged();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Could not save.");
    } finally {
      setBusy(false);
    }
  }

  async function revoke() {
    setError(null);
    setBusy(true);
    try {
      await developerApi.revokeKey(token, apiKey.id);
      onChanged();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Could not revoke.");
    } finally {
      setBusy(false);
      setConfirmingRevoke(false);
    }
  }

  return (
    <li
      className={`rounded-card border border-border p-5 ${revoked ? "bg-softer" : "bg-surface"}`}
    >
      <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2.5">
            <h3
              className={`text-lead font-extrabold tracking-[-0.02em] ${revoked ? "text-muted line-through" : "text-ink"}`}
            >
              {apiKey.label}
            </h3>
            <StatusChip tone={revoked ? "revoked" : "live"}>
              {revoked ? `Revoked ${formatDate(apiKey.revoked_at)}` : "Active"}
            </StatusChip>
          </div>
          <code className="mt-2 block font-mono text-small text-slate">
            {apiKey.key_prefix}…
          </code>
        </div>

        {!revoked &&
          (confirmingRevoke ? (
            <div className="flex items-center gap-2">
              <Button variant="danger" busy={busy} onClick={revoke}>
                Yes, revoke it
              </Button>
              <button
                type="button"
                onClick={() => setConfirmingRevoke(false)}
                className="px-2 py-3 text-small font-semibold text-secondary hover:text-ink"
              >
                Keep
              </button>
            </div>
          ) : (
            <Button
              variant="secondary"
              onClick={() => setConfirmingRevoke(true)}
              className="!h-10 !px-4"
            >
              Revoke
            </Button>
          ))}
      </div>

      {confirmingRevoke && (
        <p className="mt-3 text-small text-secondary">
          Any server still sending this key will start getting{" "}
          <code className="font-mono">401</code> on its very next request.
          Deliveries already booked with it carry on.
        </p>
      )}

      <dl className="mt-4 grid grid-cols-2 gap-x-6 gap-y-2 border-t border-divider pt-4 text-small sm:grid-cols-3">
        <div>
          <dt className="text-micro font-semibold text-muted">Created</dt>
          <dd className="mt-0.5 font-semibold text-ink">
            {formatDate(apiKey.created_at)}
          </dd>
        </div>
        <div>
          <dt className="text-micro font-semibold text-muted">Last used</dt>
          <dd className="mt-0.5 font-semibold text-ink">
            {formatDate(apiKey.last_used_at)}
          </dd>
        </div>
        <div className="col-span-2 sm:col-span-1">
          <dt className="text-micro font-semibold text-muted">Webhook</dt>
          <dd className="mt-0.5 break-all font-semibold text-ink">
            {apiKey.webhook_url ?? (
              <span className="font-medium text-muted">Not set</span>
            )}
          </dd>
        </div>
      </dl>

      {!revoked && (
        <div className="mt-4">
          {editingWebhook ? (
            <form onSubmit={saveWebhook} className="flex flex-col gap-4">
              <Field
                label="Callback URL"
                type="url"
                value={webhookUrl}
                onChange={setWebhookUrl}
                placeholder="https://yourserver.example/hooks/okadadrop"
                hint="Saving issues a new signing secret and retires the old one. Leave empty to stop callbacks."
              />
              <div className="flex flex-wrap gap-2">
                <Button type="submit" busy={busy}>
                  Save webhook
                </Button>
                <Button
                  type="button"
                  variant="secondary"
                  onClick={() => {
                    setEditingWebhook(false);
                    setWebhookUrl(apiKey.webhook_url ?? "");
                    setError(null);
                  }}
                >
                  Cancel
                </Button>
              </div>
            </form>
          ) : (
            <button
              type="button"
              onClick={() => setEditingWebhook(true)}
              className="inline-flex items-center gap-1.5 text-small font-bold text-signal hover:text-tint-ink"
            >
              <Icon name="bolt" size={16} strokeWidth={2.2} />
              {apiKey.webhook_url ? "Change webhook" : "Add a webhook"}
            </button>
          )}
        </div>
      )}

      {freshSecret && (
        <div className="mt-4 rounded-field border border-tint-border bg-tint p-4">
          <p className="text-small font-extrabold text-tint-ink">
            New signing secret — copy it now
          </p>
          <p className="mt-1 text-micro text-tint-ink">
            This is the only time it is shown. Use it to verify the{" "}
            <code className="font-mono">X-Soma-Signature</code> header on every
            callback.
          </p>
          <div className="mt-3">
            <CopyValue value={freshSecret} label="webhook signing secret" />
          </div>
          <button
            type="button"
            onClick={() => setFreshSecret(null)}
            className="mt-3 text-micro font-bold text-tint-ink underline underline-offset-2"
          >
            I&rsquo;ve saved it
          </button>
        </div>
      )}

      {error && (
        <div className="mt-4">
          <Notice tone="error">{error}</Notice>
        </div>
      )}
    </li>
  );
}
