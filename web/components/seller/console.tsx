"use client";

import { useCallback, useEffect, useState } from "react";
import { SellerAuthPanel } from "@/components/seller/auth-panel";
import { ItemsPanel } from "@/components/seller/items-panel";
import { OrdersPanel } from "@/components/seller/orders-panel";
import { StorePanel } from "@/components/seller/store-panel";
import { StoreShell, type ShellTab } from "@/components/seller/store-shell";
import { useOrders } from "@/components/seller/use-orders";
import { ConsoleShell } from "@/components/developers/console-shell";
import { Button, Notice, QuietButton } from "@/components/developers/ui";
import { Icon, SomaMark } from "@/components/icons";
import {
  ApiError,
  readSellerToken,
  sellerApi,
  writeSellerToken,
  type Seller,
  type SellerAuthResponse,
  type Store,
  type StoreItem,
} from "@/lib/seller-api";

const TABS = [
  { id: "orders", label: "Orders", icon: "package" },
  { id: "catalog", label: "Catalog", icon: "grid" },
  { id: "store", label: "Store", icon: "pin" },
] as const satisfies readonly ShellTab<string>[];

type Tab = (typeof TABS)[number]["id"];

const isTab = (value: string): value is Tab =>
  TABS.some((tab) => tab.id === value);

/**
 * The seller dashboard.
 *
 * Entirely client-side, like the developer portal: the token lives in this
 * browser and every request goes straight to the OkadaDrop API, so the Next
 * server never sees a credential and the page ships as static HTML.
 *
 * It wears two different shells, because it is two different things. Signed
 * out, it is a page of the website — someone deciding whether to sell, who
 * wants the marketing nav. Signed in, it is a tool, and the marketing chrome is
 * four bands of scrolling between a seller and their order queue. See
 * {@link StoreShell}.
 */
export function SellerConsole() {
  const [token, setToken] = useState<string | null>(null);
  const [seller, setSeller] = useState<Seller | null>(null);
  const [store, setStore] = useState<Store | null>(null);
  const [items, setItems] = useState<StoreItem[]>([]);
  // Until the stored token has been read and verified we render neither view —
  // flashing the sign-in form at a signed-in seller on every reload is worse
  // than a moment of nothing, and swapping one shell for the other in front of
  // them is worse still.
  const [restoring, setRestoring] = useState(true);
  // A session that existed and couldn't be checked is not a signed-out seller.
  // Keeping the two apart is what stops a dropped connection from showing a
  // working store owner a "create an account" form.
  const [offline, setOffline] = useState(false);
  const [hadSession, setHadSession] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("orders");

  const signOut = useCallback(() => {
    writeSellerToken(null);
    setToken(null);
    setSeller(null);
    setStore(null);
    setItems([]);
    setOffline(false);
    setHadSession(true);
  }, []);

  const load = useCallback(async (active: string) => {
    const [me, loadedStore, loadedItems] = await Promise.all([
      sellerApi.me(active),
      sellerApi.getStore(active),
      sellerApi.listItems(active),
    ]);
    setSeller(me);
    setStore(loadedStore);
    setItems(loadedItems);
  }, []);

  const restore = useCallback(
    (stored: string) => {
      setRestoring(true);
      setOffline(false);
      load(stored)
        .then(() => setToken(stored))
        .catch((caught) => {
          if (caught instanceof ApiError && caught.isUnauthorized) {
            writeSellerToken(null);
            setError(
              "Your session expired. Sign in again to pick up where you left off.",
            );
          } else if (caught instanceof ApiError && caught.code === "network_error") {
            // The token is still good — keep it, and say what is actually wrong.
            setOffline(true);
          } else {
            setError(
              caught instanceof ApiError
                ? caught.message
                : "Couldn't open your dashboard. Try again.",
            );
          }
        })
        .finally(() => setRestoring(false));
    },
    [load],
  );

  useEffect(() => {
    const stored = readSellerToken();
    if (!stored) {
      setRestoring(false);
      return;
    }
    setHadSession(true);
    restore(stored);
  }, [restore]);

  // Deep-linkable and refresh-safe. A hash rather than a query string because
  // this site is a static export with no router on the other end.
  useEffect(() => {
    const fromHash = window.location.hash.replace("#", "");
    if (isTab(fromHash)) setTab(fromHash);
  }, []);

  const selectTab = useCallback((next: Tab) => {
    setTab(next);
    window.history.replaceState(null, "", `#${next}`);
    // Landing halfway down the previous panel is disorienting when the panels
    // are different lengths.
    window.scrollTo({ top: 0, behavior: "smooth" });
  }, []);

  const refreshItems = useCallback(async () => {
    if (!token) return;
    try {
      setItems(await sellerApi.listItems(token));
    } catch (caught) {
      if (caught instanceof ApiError && caught.isUnauthorized) signOut();
      else
        setError(
          caught instanceof ApiError
            ? caught.message
            : "Couldn't refresh your catalog.",
        );
    }
  }, [token, signOut]);

  function onAuthenticated(auth: SellerAuthResponse) {
    writeSellerToken(auth.access_token);
    setToken(auth.access_token);
    setSeller(auth.seller);
    setError(null);
    setOffline(false);
    // Pull the store + catalog for the freshly signed-in session.
    load(auth.access_token).catch(() => {});
  }

  if (restoring) return <BootScreen />;

  if (offline) {
    return (
      <BareShell onSignOut={signOut}>
        <div className="mx-auto max-w-[30rem] py-16 text-center">
          <span className="mx-auto grid h-12 w-12 place-items-center rounded-full bg-soft text-slate">
            <Icon name="signal" size={22} strokeWidth={2} />
          </span>
          <h1 className="mt-4 text-h3 text-ink">Can&rsquo;t reach OkadaDrop</h1>
          <p className="mt-2 text-body text-secondary">
            You&rsquo;re still signed in — we just couldn&rsquo;t load your store.
            Check your connection and try again.
          </p>
          <div className="mt-6 flex justify-center">
            <Button
              onClick={() => {
                const stored = readSellerToken();
                if (stored) restore(stored);
                else setOffline(false);
              }}
            >
              Try again
            </Button>
          </div>
        </div>
      </BareShell>
    );
  }

  // Signed out: still a page of the website, and deliberately so.
  if (!token || !seller || !store) {
    return (
      <ConsoleShell
        title="Sell on OkadaDrop"
        intro="Take orders from your own storefront and let us handle every delivery. Set up your store, add your items, and we find a rider each time you mark an order ready."
        eyebrow={{ icon: "grid", label: "For sellers" }}
        back={{ href: "/", label: "OkadaDrop home" }}
      >
        {error && (
          <div className="mx-auto mb-6 max-w-[26rem]">
            <Notice tone="error">{error}</Notice>
          </div>
        )}
        <SellerAuthPanel
          initialMode={hadSession ? "signin" : "signup"}
          onAuthenticated={onAuthenticated}
        />
      </ConsoleShell>
    );
  }

  return (
    <SignedIn
      token={token}
      seller={seller}
      store={store}
      items={items}
      tab={tab}
      onSelectTab={selectTab}
      onStoreChanged={setStore}
      onItemsChanged={refreshItems}
      onSignOut={signOut}
      error={error}
      onError={setError}
    />
  );
}

/* ----------------------------------------------------------- signed in --- */

function SignedIn({
  token,
  seller,
  store,
  items,
  tab,
  onSelectTab,
  onStoreChanged,
  onItemsChanged,
  onSignOut,
  error,
  onError,
}: {
  token: string;
  seller: Seller;
  store: Store;
  items: StoreItem[];
  tab: Tab;
  onSelectTab: (tab: Tab) => void;
  onStoreChanged: (store: Store) => void;
  onItemsChanged: () => void;
  onSignOut: () => void;
  error: string | null;
  onError: (message: string | null) => void;
}) {
  const orders = useOrders({
    token,
    watching: tab === "orders",
    onAuthError: onSignOut,
  });

  const activeCount = orders.orders.filter(
    (order) => order.status !== "delivered" && order.status !== "cancelled",
  ).length;

  const withBadge: ShellTab<Tab>[] = TABS.map((entry) =>
    entry.id === "orders" && activeCount > 0
      ? { ...entry, badge: activeCount }
      : { ...entry },
  );

  return (
    <StoreShell
      storeName={store.name}
      isOpen={store.is_open}
      email={seller.email}
      tabs={withBadge}
      current={tab}
      onSelect={onSelectTab}
      onSignOut={onSignOut}
    >
      {error && (
        <div className="mb-6">
          <Notice
            tone="error"
            action={
              <QuietButton tone="danger" onClick={() => onError(null)}>
                Dismiss
              </QuietButton>
            }
          >
            {error}
          </Notice>
        </div>
      )}

      {tab === "orders" && (
        <OrdersPanel
          token={token}
          orders={orders.orders}
          loading={orders.loading}
          error={orders.error}
          lastUpdated={orders.lastUpdated}
          refreshing={orders.refreshing}
          onRefresh={orders.refresh}
          onAuthError={onSignOut}
          onActionError={onError}
        />
      )}
      {tab === "catalog" && (
        <ItemsPanel
          token={token}
          items={items}
          onChanged={onItemsChanged}
          onAuthError={onSignOut}
        />
      )}
      {tab === "store" && (
        <StorePanel
          token={token}
          store={store}
          onChanged={onStoreChanged}
          onAuthError={onSignOut}
        />
      )}
    </StoreShell>
  );
}

/* -------------------------------------------------------------- chrome --- */

/** The bar alone, for the states that have no store to name yet. */
function BareShell({
  onSignOut,
  children,
}: {
  onSignOut?: () => void;
  children: React.ReactNode;
}) {
  return (
    <>
      <div className="border-b border-border bg-surface">
        <div className="page flex h-16 items-center justify-between gap-4">
          <a
            href="/"
            aria-label="OkadaDrop home"
            className="flex items-center gap-2.5 text-signal transition-opacity duration-150 hover:opacity-80"
          >
            <SomaMark />
            <span className="text-body font-extrabold tracking-[-0.02em] text-ink">
              OkadaDrop
            </span>
          </a>
          {onSignOut && (
            <QuietButton onClick={onSignOut}>
              <Icon name="logout" size={17} strokeWidth={2} />
              Sign out
            </QuietButton>
          )}
        </div>
      </div>
      <main id="main" className="page">
        {children}
      </main>
    </>
  );
}

/**
 * The gap between "static HTML arrived" and "we know who you are".
 *
 * Deliberately shell-less: the alternative is to guess which of the two shells
 * to draw and swap it a moment later, and a header that changes shape under the
 * reader is worse than one that arrives a beat late.
 */
function BootScreen() {
  return (
    <div className="page py-16">
      <div className="mx-auto max-w-[64rem]" aria-hidden="true">
        <div className="flex items-center gap-3">
          <SomaMark className="text-signal" />
          <div className="h-5 w-32 rounded-full bg-soft" />
        </div>
        <div className="mt-10 h-4 w-44 rounded-full bg-soft" />
        <div className="mt-6 h-44 w-full rounded-card border border-border" />
      </div>
      <p className="sr-only" role="status">
        Opening your store…
      </p>
    </div>
  );
}
