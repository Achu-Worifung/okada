"use client";

/**
 * A fleet's own operating controls.
 *
 * Three tabs over one API, because a fleet owner arrives with one of three
 * questions and the answers have nothing to do with each other:
 *
 * * **Operations** — the rate card and the dispatch tuning. Reuses the same
 *   `SettingsPanel` our operations console uses: the same 27 fields with the
 *   same bounds and the same confirm-gating, reading through the cookie proxy
 *   instead of a shared admin key. *We* do not set the price a Ghanaian
 *   customer pays; this is where the fleet does.
 * * **Comms** — the sender ID their recipients will see, and what this month's
 *   provider spend is doing against their cap.
 * * **Integrations** — their own SMS and Maps credentials, or ours.
 */

import { usePathname, useRouter } from "next/navigation";
import { useCallback, useState } from "react";
import { Button, Field, Notice } from "@/components/ui";
import { Panel, Tabs, type TabSpec } from "@/components/console/ui";
import { SettingsPanel } from "@/components/console/settings-panel";
import {
  ApiError,
  fleetApi,
  type Integrations,
  type SenderId,
} from "@/lib/fleet-api";
import { onSessionLost } from "@/lib/console-session";
import { useLiveQuery, POLL_ELSEWHERE } from "@/lib/live/use-live-query";
import type { TenantSettings } from "@/lib/admin-api";

type TabId = "operations" | "comms" | "integrations";

const TABS: TabSpec<TabId>[] = [
  { id: "operations", label: "Operations", icon: "bolt" },
  { id: "comms", label: "Comms", icon: "mail" },
  { id: "integrations", label: "Integrations", icon: "key" },
];

export function SettingsView() {
  const router = useRouter();
  const pathname = usePathname();
  const [tab, setTab] = useState<TabId>("operations");
  const signedOut = onSessionLost(router.replace, pathname);

  return (
    <div className="space-y-6">
      <Tabs tabs={TABS} active={tab} onChange={(id) => setTab(id as TabId)} />

      {tab === "operations" && (
        <SettingsPanel
          // The fleet's lock: an httpOnly cookie through the proxy. Same form,
          // same bounds, different door.
          source={{
            read: () => fleetApi.settings() as Promise<TenantSettings>,
            update: (patch) =>
              fleetApi.updateSettings(patch as never) as Promise<TenantSettings>,
            history: () => fleetApi.settingsHistory(),
          }}
          onAuthError={signedOut}
        />
      )}
      {tab === "comms" && <CommsPanel onAuthError={signedOut} />}
      {tab === "integrations" && <IntegrationsPanel onAuthError={signedOut} />}
    </div>
  );
}

/* ----------------------------------------------------------------- comms --- */

const STATUS_COPY: Record<SenderId["status"], { tone: "info" | "success" | "error"; text: string }> = {
  none: {
    tone: "info",
    text: "You have not applied for your own sender ID yet. Texts go out under the fallback below.",
  },
  pending: {
    tone: "info",
    // The number people need. A fleet promised its own brand that discovers
    // this in week one has had a bad first week (risk C3).
    text: "With the networks. Approval usually takes about four weeks — until it lands, texts go out under the fallback below.",
  },
  approved: {
    tone: "success",
    text: "Approved. Your recipients see your own name on every message.",
  },
  rejected: {
    tone: "error",
    text: "The networks rejected it. They refuse anything resembling a bank or a network — try a different name.",
  },
};

function CommsPanel({ onAuthError }: { onAuthError: () => void }) {
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const sender = useLiveQuery<SenderId>({
    fetcher: useCallback(() => fleetApi.senderId(), []),
    intervals: { foreground: POLL_ELSEWHERE },
    errorMessage: "Couldn't load your sender ID.",
    onAuthError,
  });

  async function apply() {
    setBusy(true);
    setError(null);
    try {
      await fleetApi.applyForSenderId(draft.trim());
      setDraft("");
      sender.refresh();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "That didn't work.");
    } finally {
      setBusy(false);
    }
  }

  const status = sender.data?.status ?? "none";
  const copy = STATUS_COPY[status];

  return (
    <Panel
      title="The name on your texts"
      description="Ghanaian networks approve sender IDs individually. Eleven characters, and nothing that looks like a bank or a network."
    >
      {error && (
        <div className="mb-4">
          <Notice tone="error">{error}</Notice>
        </div>
      )}
      <Notice tone={copy.tone}>{copy.text}</Notice>

      <dl className="mt-5 grid gap-4 sm:grid-cols-2">
        <div>
          <dt className="text-micro font-bold uppercase tracking-[0.06em] text-muted">
            Your sender ID
          </dt>
          <dd className="mt-1 text-body font-bold text-ink">
            {sender.data?.sender_id ?? "Not applied for"}
          </dd>
        </div>
        <div>
          <dt className="text-micro font-bold uppercase tracking-[0.06em] text-muted">
            What recipients see right now
          </dt>
          <dd className="mt-1 text-body font-bold text-ink">
            {status === "approved"
              ? sender.data?.sender_id
              : sender.data?.fallback_sender_id ?? "—"}
          </dd>
        </div>
      </dl>

      {status !== "approved" && (
        <div className="mt-5 flex flex-wrap items-end gap-3">
          <div className="min-w-[14rem]">
            <Field
              label={status === "pending" ? "Apply for a different one" : "Apply for yours"}
              hint="3–11 characters."
              value={draft}
              onChange={setDraft}
              maxLength={11}
            />
          </div>
          <Button busy={busy} disabled={draft.trim().length < 3} onClick={apply}>
            Apply
          </Button>
        </div>
      )}
    </Panel>
  );
}

/* ---------------------------------------------------------- integrations --- */

const PROVIDERS = [
  {
    key: "sms_api_key",
    setKey: "sms_api_key_set" as const,
    hintKey: "sms_api_key_hint" as const,
    title: "SMS",
    blank:
      "We send on our own account and bill the messages through as a line on your invoice.",
    yours:
      "We send on your Arkesel account, so the cost is yours directly and you see it on their dashboard.",
  },
  {
    key: "maps_api_key",
    setKey: "maps_api_key_set" as const,
    hintKey: "maps_api_key_hint" as const,
    title: "Google Maps",
    blank:
      "Addresses resolve through the free stack — your own saved places first, then OpenStreetMap. Costs nothing and handles most of Accra.",
    yours: "Addresses resolve through Google, billed to your own key.",
  },
  {
    key: "locationiq_api_key",
    setKey: "locationiq_api_key_set" as const,
    hintKey: "locationiq_api_key_hint" as const,
    title: "LocationIQ",
    blank:
      "Not used. Add a key and we fall back to it when the free stack cannot place an address confidently.",
    yours: "Used only when the free stack is unsure about an address.",
  },
];

function IntegrationsPanel({ onAuthError }: { onAuthError: () => void }) {
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  const integrations = useLiveQuery<Integrations>({
    fetcher: useCallback(() => fleetApi.integrations(), []),
    intervals: { foreground: POLL_ELSEWHERE },
    errorMessage: "Couldn't load your integrations.",
    onAuthError,
  });

  async function save() {
    setBusy(true);
    setError(null);
    setSaved(false);
    try {
      await fleetApi.updateIntegrations(drafts);
      setDrafts({});
      setSaved(true);
      integrations.refresh();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "That didn't save.");
    } finally {
      setBusy(false);
    }
  }

  const data = integrations.data;

  return (
    <Panel
      title="Your own provider accounts"
      description="Bring your own keys and the cost is yours directly. Leave them blank and we cover it — on the cheaper tiers that means the free stack, which is why they are cheap."
    >
      {error && (
        <div className="mb-4">
          <Notice tone="error">{error}</Notice>
        </div>
      )}
      {saved && (
        <div className="mb-4">
          <Notice tone="success">Saved.</Notice>
        </div>
      )}

      <div className="space-y-5">
        {PROVIDERS.map((provider) => {
          const isSet = data?.[provider.setKey] ?? false;
          const hint = data?.[provider.hintKey];
          return (
            <div key={provider.key} className="rounded-card border border-border p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-small font-bold text-ink">{provider.title}</p>
                <p className="font-mono text-micro text-muted">
                  {isSet ? `${hint}… (yours)` : "ours"}
                </p>
              </div>
              <p className="measure mt-1 text-micro text-secondary">
                {isSet ? provider.yours : provider.blank}
              </p>
              <div className="mt-3">
                <Field
                  label={isSet ? "Replace the key" : "Add your key"}
                  // Write-only: the stored value is never sent back, so there
                  // is nothing here to read out of a screen or a bundle.
                  hint={
                    isSet
                      ? "Leave blank to keep it. Type a single space and save to go back to ours."
                      : undefined
                  }
                  type="password"
                  value={drafts[provider.key] ?? ""}
                  onChange={(value) =>
                    setDrafts((current) => ({ ...current, [provider.key]: value }))
                  }
                  autoComplete="off"
                />
              </div>
            </div>
          );
        })}
      </div>

      <div className="mt-5">
        <Button
          busy={busy}
          disabled={Object.values(drafts).every((v) => v === "")}
          onClick={save}
        >
          Save credentials
        </Button>
      </div>
    </Panel>
  );
}
