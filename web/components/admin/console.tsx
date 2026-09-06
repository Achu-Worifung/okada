"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Notice } from "@/components/ui";
import { BillingPanel } from "@/components/admin/billing-panel";
import { BroadcastPanel } from "@/components/admin/broadcast-panel";
import { DisputesPanel } from "@/components/admin/disputes-panel";
import { FleetsPanel } from "@/components/admin/fleets-panel";
import { JobsPanel } from "@/components/admin/jobs-panel";
import { KeyGate } from "@/components/admin/key-gate";
import { OverviewPanel } from "@/components/admin/overview-panel";
import { RegionsPanel } from "@/components/admin/regions-panel";
import { RidersPanel } from "@/components/admin/riders-panel";
import { SettingsPanel } from "@/components/console/settings-panel";
import { TenantSwitcher } from "@/components/admin/tenant-switcher";
import { Tabs, tabButtonId, tabPanelId, type TabSpec } from "@/components/console/ui";
import { Icon, SomaMark } from "@/components/icons";
import {
  ApiError,
  API_BASE_URL,
  adminApi,
  readAdminKey,
  writeAdminKey,
  type AdminOverview,
  type TenantSettings,
} from "@/lib/admin-api";

type Tab =
  | "fleets"
  | "billing"
  | "overview"
  | "jobs"
  | "riders"
  | "disputes"
  | "regions"
  | "broadcast"
  | "settings";

/** Tabs that read or change one fleet's own operational data, rather than the
 *  platform as a whole. Gated behind the tenant switcher — see `insideFleet`
 *  below — because every one of them is bound by RLS to *some* tenant, and
 *  answering about a fleet nobody chose is exactly the confusion this console
 *  used to cause by default. */
const FLEET_SCOPED_TABS = new Set<Tab>([
  "overview",
  "jobs",
  "riders",
  "disputes",
  "regions",
  "broadcast",
  "settings",
]);

const OVERVIEW_POLL_MS = 15000;

/**
 * The admin console shell.
 *
 * Fully client-side — the admin key lives in this browser and every request
 * goes straight to the OkadaDrop API, so the Next server never handles a credential
 * and `/admin` is served as static HTML like the rest of the site.
 *
 * This is the Fleet OS platform team's console, not a marketplace operator's:
 * the landing tab is the fleet roster, not a single tenant's delivery stats.
 * Everything below the divider in the tab bar belongs to *a* fleet, and only
 * renders once the operator has switched into one — see `TenantSwitcher`.
 */
export function AdminConsole() {
  const [adminKey, setAdminKey] = useState<string | null>(null);
  const [overview, setOverview] = useState<AdminOverview | null>(null);
  const [settings, setSettings] = useState<TenantSettings | null>(null);
  const [tab, setTab] = useState<Tab>("fleets");
  const [restoring, setRestoring] = useState(true);
  /** The fleet currently being supported, by name — null when nobody has
   *  switched into one. Drives both the fleet-scoped tabs' gate and, via the
   *  epoch below, forcing them to forget a previous fleet's data. */
  const [insideFleet, setInsideFleet] = useState<string | null>(null);
  /**
   * Bumped whenever `insideFleet` actually changes (including to/from null).
   *
   * Used as a React `key` on the panel container, so every fleet-scoped panel
   * unmounts and remounts and therefore re-fetches. Nothing on screen may
   * survive a switch: a roster left over from the previous fleet, sitting
   * under a banner naming the new one, is the single worst thing this console
   * could show.
   */
  const [epoch, setEpoch] = useState(0);
  const priorInsideFleet = useRef<string | null>(null);
  useEffect(() => {
    if (priorInsideFleet.current !== insideFleet) {
      priorInsideFleet.current = insideFleet;
      setEpoch((n) => n + 1);
    }
  }, [insideFleet]);

  const signOut = useCallback(() => {
    writeAdminKey(null);
    setAdminKey(null);
    setOverview(null);
    setSettings(null);
    setInsideFleet(null);
    setTab("fleets");
  }, []);

  const refreshOverview = useCallback(
    async (key: string) => {
      try {
        setOverview(await adminApi.overview(key));
      } catch (caught) {
        if (caught instanceof ApiError && caught.status === 403) signOut();
      }
    },
    [signOut],
  );

  /** The launch settings colour a couple of fleet-scoped panels (an hourly-pay
   *  stat on the overview, wage columns on the roster), so they're loaded once
   *  here and passed down rather than fetched per panel. */
  const refreshSettings = useCallback(
    async (key: string) => {
      try {
        setSettings(await adminApi.settings(key));
      } catch (caught) {
        if (caught instanceof ApiError && caught.status === 403) signOut();
      }
    },
    [signOut],
  );

  // Restore a stored key, verifying it with one real request before unlocking.
  // `/admin/tenants` is the one endpoint that was always meant to answer
  // platform-wide with no fleet chosen, which makes it the correct thing to
  // verify a key against — `/admin/overview` would silently succeed against
  // whichever tenant the key defaults to, verifying nothing about the key
  // itself being platform-scoped.
  useEffect(() => {
    const stored = readAdminKey();
    if (!stored) {
      setRestoring(false);
      return;
    }
    let cancelled = false;
    adminApi
      .tenants(stored)
      .then(() => {
        if (cancelled) return;
        setAdminKey(stored);
      })
      .catch(() => {
        if (!cancelled) writeAdminKey(null);
      })
      .finally(() => {
        if (!cancelled) setRestoring(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  // Re-read settings whenever a fleet-scoped tab could need them, rather than
  // once per session: a shared key means a second operator can change them
  // under you, and it's one small request. `epoch` is in here too — after a
  // switch these are a different fleet's rate card.
  useEffect(() => {
    if (adminKey && insideFleet) refreshSettings(adminKey);
  }, [adminKey, insideFleet, tab, epoch, refreshSettings]);

  // Poll headline metrics while supporting a fleet, so the badges track
  // reality. There is nothing to poll — and nothing to badge — with no fleet
  // chosen, so this simply doesn't run then.
  const keyRef = useRef<string | null>(null);
  keyRef.current = adminKey;
  useEffect(() => {
    if (!adminKey || !insideFleet) return;
    refreshOverview(adminKey);
    const id = window.setInterval(() => {
      if (keyRef.current) refreshOverview(keyRef.current);
    }, OVERVIEW_POLL_MS);
    return () => window.clearInterval(id);
    // `epoch` restarts the poll after a switch, so the headline numbers stop
    // describing the fleet we just left.
  }, [adminKey, insideFleet, epoch, refreshOverview]);

  function onUnlocked(key: string) {
    writeAdminKey(key);
    setAdminKey(key);
  }

  if (restoring) {
    return (
      <p className="py-24 text-center text-small text-muted" role="status">
        Loading the console…
      </p>
    );
  }

  if (!adminKey) {
    return (
      <Shell>
        <KeyGate onUnlocked={onUnlocked} />
      </Shell>
    );
  }

  const badges = {
    jobs: overview ? overview.active_deliveries + overview.pending_deliveries : 0,
    riders: overview
      ? overview.pending_verifications + overview.action_needed_drivers
      : 0,
    disputes: overview ? overview.open_disputes : 0,
  };

  const active = FLEET_SCOPED_TABS.has(tab) && !insideFleet;

  return (
    <Shell onSignOut={signOut}>
      {/* Platform tabs run the business: standing fleets up and getting paid.
          Everything past the divider is one fleet's own operation, and only
          answers once the switcher below has named one. */}
      <Tabs<Tab>
        tabs={
          [
            { id: "fleets", label: "Fleets", icon: "route" },
            { id: "billing", label: "Billing", icon: "receipt" },
            { id: "overview", label: "Overview", icon: "grid", startsGroup: true },
            {
              id: "jobs",
              label: "Jobs",
              icon: "package",
              badge: badges.jobs,
              badgeLabel: "jobs needing attention",
            },
            {
              id: "riders",
              label: "Riders",
              icon: "bike",
              badge: badges.riders,
              badgeLabel: "riders to review",
            },
            {
              id: "disputes",
              label: "Disputes",
              icon: "shield",
              badge: badges.disputes,
              badgeLabel: "disputes to review",
            },
            { id: "regions", label: "Regions", icon: "pin" },
            { id: "broadcast", label: "Broadcasts", icon: "signal" },
            { id: "settings", label: "Settings", icon: "wallet" },
          ] satisfies TabSpec<Tab>[]
        }
        active={tab}
        onChange={setTab}
      />

      {/* Above the panels, not inside a tab: which fleet these screens are
          about is not a setting to go and find, it is context for all of
          them. */}
      <TenantSwitcher adminKey={adminKey} onSwitched={setInsideFleet} />

      <div
        key={epoch}
        role="tabpanel"
        id={tabPanelId(tab)}
        aria-labelledby={tabButtonId(tab)}
        tabIndex={-1}
        className="mt-8 focus-visible:outline-none"
      >
        {tab === "fleets" && <FleetsPanel adminKey={adminKey} onAuthError={signOut} />}
        {tab === "billing" && <BillingPanel adminKey={adminKey} />}

        {active ? (
          <Notice tone="info" icon="route">
            This belongs to a fleet, so seeing it means switching into that
            fleet first — on the record, like every other cross-tenant read.
            Use the switcher above.
          </Notice>
        ) : (
          <>
            {tab === "overview" &&
              (overview ? (
                <OverviewPanel data={overview} settings={settings} />
              ) : (
                <p className="py-12 text-center text-small text-muted" role="status">
                  Loading metrics…
                </p>
              ))}
            {tab === "jobs" && (
              <JobsPanel adminKey={adminKey} onAuthError={signOut} />
            )}
            {tab === "riders" && (
              <RidersPanel
                adminKey={adminKey}
                onAuthError={signOut}
                onReviewed={() => refreshOverview(adminKey)}
                settings={settings}
              />
            )}
            {tab === "disputes" && (
              <DisputesPanel
                adminKey={adminKey}
                onAuthError={signOut}
                onResolved={() => refreshOverview(adminKey)}
              />
            )}
            {tab === "regions" && (
              <RegionsPanel
                adminKey={adminKey}
                onAuthError={signOut}
                settings={settings}
              />
            )}
            {tab === "broadcast" && (
              <BroadcastPanel
                adminKey={adminKey}
                onAuthError={signOut}
                overview={overview}
              />
            )}
            {tab === "settings" && (
              <SettingsPanel
                // Our lock: the shared admin key, on whichever tenant is bound.
                source={{
                  read: () => adminApi.settings(adminKey),
                  update: (patch) => adminApi.updateSettings(adminKey, patch),
                  history: () => adminApi.settingsHistory(adminKey),
                }}
                onAuthError={signOut}
                onSaved={setSettings}
              />
            )}
          </>
        )}
      </div>
    </Shell>
  );
}

/** The console's own chrome — a solid brand bar and a wide content column,
 *  distinct from the marketing site's shell. */
function Shell({
  children,
  onSignOut,
}: {
  children: React.ReactNode;
  onSignOut?: () => void;
}) {
  return (
    <div className="min-h-screen bg-soft">
      <header className="sticky top-0 z-30 border-b border-border bg-surface">
        <div className="mx-auto flex h-16 max-w-[1200px] items-center justify-between gap-4 px-[var(--space-gutter)]">
          <div className="flex items-center gap-2.5">
            <SomaMark className="text-signal" />
            <span className="text-[1.2rem] font-extrabold tracking-[-0.035em] text-ink">
              OkadaDrop
            </span>
            <span className="rounded-full bg-tint px-2 py-0.5 text-micro font-bold text-tint-ink">
              Admin
            </span>
          </div>
          {onSignOut && (
            <button
              type="button"
              onClick={onSignOut}
              className="inline-flex items-center gap-2 py-2 text-small font-bold text-secondary transition-colors duration-150 hover:text-ink"
            >
              <Icon name="logout" size={17} strokeWidth={2} />
              Lock
            </button>
          )}
        </div>
      </header>

      <main className="mx-auto max-w-[1200px] px-[var(--space-gutter)] py-8 sm:py-10">
        {children}
      </main>

      <footer className="mx-auto max-w-[1200px] px-[var(--space-gutter)] pb-10">
        <p className="border-t border-border pt-6 text-micro text-muted">
          Talking to <code className="font-mono">{API_BASE_URL}</code>
        </p>
      </footer>
    </div>
  );
}
