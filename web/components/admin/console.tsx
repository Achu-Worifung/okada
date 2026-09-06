"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { BroadcastPanel } from "@/components/admin/broadcast-panel";
import { DisputesPanel } from "@/components/admin/disputes-panel";
import { DriversPanel } from "@/components/admin/drivers-panel";
import { FleetsPanel } from "@/components/admin/fleets-panel";
import { KeyGate } from "@/components/admin/key-gate";
import { OrdersPanel } from "@/components/admin/orders-panel";
import { OverviewPanel } from "@/components/admin/overview-panel";
import { RegionsPanel } from "@/components/admin/regions-panel";
import { SettingsPanel } from "@/components/console/settings-panel";
import { TenantSwitcher } from "@/components/admin/tenant-switcher";
import { BillingPanel } from "@/components/admin/billing-panel";
import { UsersPanel } from "@/components/admin/users-panel";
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
  | "overview"
  | "orders"
  | "drivers"
  | "users"
  | "disputes"
  | "fleets"
  | "regions"
  | "broadcast"
  | "billing"
  | "settings";

const OVERVIEW_POLL_MS = 15000;

/**
 * The admin console shell.
 *
 * Fully client-side — the admin key lives in this browser and every request
 * goes straight to the OkadaDrop API, so the Next server never handles a credential
 * and `/admin` is served as static HTML like the rest of the site. Headline
 * metrics are polled so the tab badges (orders in flight, drivers to review)
 * stay current wherever the operator is.
 */
export function AdminConsole() {
  const [adminKey, setAdminKey] = useState<string | null>(null);
  const [overview, setOverview] = useState<AdminOverview | null>(null);
  const [settings, setSettings] = useState<TenantSettings | null>(null);
  const [tab, setTab] = useState<Tab>("overview");
  const [restoring, setRestoring] = useState(true);
  /**
   * Bumped when the console switches into a different fleet.
   *
   * Used as a React `key` on the panel container, so every panel unmounts and
   * remounts and therefore re-fetches. Nothing on screen may survive a switch:
   * a roster left over from the previous fleet, sitting under a banner naming
   * the new one, is the single worst thing this console could show.
   */
  const [epoch, setEpoch] = useState(0);

  const signOut = useCallback(() => {
    writeAdminKey(null);
    setAdminKey(null);
    setOverview(null);
    setSettings(null);
    setTab("overview");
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

  /** The launch settings colour the rest of the console (an hourly-pay stat on
   *  the overview, wage columns on the roster), so they're loaded once here and
   *  passed down rather than fetched per panel. */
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
  useEffect(() => {
    const stored = readAdminKey();
    if (!stored) {
      setRestoring(false);
      return;
    }
    let cancelled = false;
    adminApi
      .overview(stored)
      .then((data) => {
        if (cancelled) return;
        setOverview(data);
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

  // Re-read on every tab change rather than once per session: the settings
  // colour three other tabs, one shared key means a second operator can change
  // them under you, and it's one small request. `epoch` is in here too — after
  // a switch these are a different fleet's rate card.
  useEffect(() => {
    if (adminKey) refreshSettings(adminKey);
  }, [adminKey, tab, epoch, refreshSettings]);

  // Poll headline metrics so the badges track reality.
  const keyRef = useRef<string | null>(null);
  keyRef.current = adminKey;
  useEffect(() => {
    if (!adminKey) return;
    const id = window.setInterval(() => {
      if (keyRef.current) refreshOverview(keyRef.current);
    }, OVERVIEW_POLL_MS);
    return () => window.clearInterval(id);
    // `epoch` restarts the poll after a switch, so the headline numbers stop
    // describing the fleet we just left.
  }, [adminKey, epoch, refreshOverview]);

  function onUnlocked(key: string) {
    writeAdminKey(key);
    setAdminKey(key);
    refreshOverview(key);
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
    overview: 0,
    orders: overview ? overview.active_deliveries + overview.pending_deliveries : 0,
    drivers: overview
      ? overview.pending_verifications + overview.action_needed_drivers
      : 0,
    disputes: overview ? overview.open_disputes : 0,
  };

  return (
    <Shell onSignOut={signOut}>
      {/* The bar is split into two groups: the day-to-day operational queues
          (orders, drivers, disputes) and the platform-configuration views
          (regions, broadcasts, settings). */}
      <Tabs<Tab>
        tabs={
          [
            { id: "overview", label: "Overview", icon: "grid" },
            {
              id: "orders",
              label: "Live orders",
              icon: "package",
              badge: badges.orders,
              badgeLabel: "orders needing attention",
            },
            {
              id: "drivers",
              label: "Drivers",
              icon: "bike",
              badge: badges.drivers,
              badgeLabel: "drivers to review",
            },
            { id: "users", label: "Customers", icon: "users" },
            {
              id: "disputes",
              label: "Disputes",
              icon: "shield",
              badge: badges.disputes,
              badgeLabel: "disputes to review",
            },
            { id: "fleets", label: "Fleets", icon: "route", startsGroup: true },
            { id: "regions", label: "Regions", icon: "pin" },
            { id: "broadcast", label: "Broadcasts", icon: "signal" },
            { id: "billing", label: "Billing", icon: "receipt" },
            { id: "settings", label: "Settings", icon: "wallet" },
          ] satisfies TabSpec<Tab>[]
        }
        active={tab}
        onChange={setTab}
      />

      {/* Above the panels, not inside a tab: which company these screens are
          about is not a setting to go and find, it is context for all of
          them. */}
      <TenantSwitcher adminKey={adminKey} onSwitched={() => setEpoch((n) => n + 1)} />

      <div
        key={epoch}
        role="tabpanel"
        id={tabPanelId(tab)}
        aria-labelledby={tabButtonId(tab)}
        tabIndex={-1}
        className="mt-8 focus-visible:outline-none"
      >
        {tab === "overview" &&
          (overview ? (
            <OverviewPanel data={overview} settings={settings} />
          ) : (
            <p className="py-12 text-center text-small text-muted" role="status">
              Loading metrics…
            </p>
          ))}
        {tab === "orders" && (
          <OrdersPanel adminKey={adminKey} onAuthError={signOut} />
        )}
        {tab === "drivers" && (
          <DriversPanel
            adminKey={adminKey}
            onAuthError={signOut}
            onReviewed={() => refreshOverview(adminKey)}
            settings={settings}
          />
        )}
        {tab === "users" && (
          <UsersPanel
            adminKey={adminKey}
            onAuthError={signOut}
            onModerated={() => refreshOverview(adminKey)}
          />
        )}
        {tab === "disputes" && (
          <DisputesPanel
            adminKey={adminKey}
            onAuthError={signOut}
            onResolved={() => refreshOverview(adminKey)}
          />
        )}
        {tab === "fleets" && (
          <FleetsPanel adminKey={adminKey} onAuthError={signOut} />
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
        {tab === "billing" && <BillingPanel adminKey={adminKey} />}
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
