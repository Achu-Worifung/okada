"use client";

import { useCallback, useEffect, useState } from "react";
import { SellerAuthPanel } from "@/components/seller/auth-panel";
import { CatalogPanel } from "@/components/seller/catalog-panel";
import { OrdersPanel } from "@/components/seller/orders-panel";
import { OverviewPanel } from "@/components/seller/overview-panel";
import { ProfilePanel } from "@/components/seller/profile-panel";
import { StorePanel } from "@/components/seller/store-panel";
import { useOrders } from "@/components/seller/use-orders";
import {
  AppShell,
  BootScreen,
  OfflineScreen,
  type ShellLink,
  type ShellTab,
} from "@/components/app-shell";
import { ConsoleShell } from "@/components/developers/console-shell";
import {
  Notice,
  QuietButton,
  scrollBehavior,
} from "@/components/developers/ui";
import { VerifyEmailBanner } from "@/components/verify-banner";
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
  // Overview first, and the tab a seller lands on: opening the dashboard is
  // usually a question ("how is today going?"), not a task.
  { id: "overview", label: "Overview", icon: "bolt" },
  { id: "orders", label: "Orders", icon: "package" },
  { id: "catalog", label: "Catalog", icon: "grid" },
  { id: "store", label: "Store", icon: "pin" },
  { id: "account", label: "Account", icon: "users" },
] as const satisfies readonly ShellTab<string>[];

/** Where a seller wants to go from the account menu. */
const LINKS: readonly ShellLink[] = [
  { href: "/contact#support", label: "Get help", icon: "phone" },
  { href: "/", label: "OkadaDrop home", icon: "chevronLeft" },
];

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
 * {@link AppShell}.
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
  const [tab, setTab] = useState<Tab>("overview");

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
  //
  // The listener matters as much as the initial read: changing only the hash is
  // a *same-document* navigation, so nothing remounts. Without it, following a
  // `#store` link from elsewhere on the page — or typing one into the address
  // bar — changes the URL and leaves the tab where it was.
  useEffect(() => {
    const apply = () => {
      const fromHash = window.location.hash.replace("#", "");
      if (isTab(fromHash)) setTab(fromHash);
    };
    apply();
    window.addEventListener("hashchange", apply);
    return () => window.removeEventListener("hashchange", apply);
  }, []);

  const selectTab = useCallback(
    (next: Tab, { toTop = true }: { toTop?: boolean } = {}) => {
      setTab(next);
      window.history.replaceState(null, "", `#${next}`);
      // Landing halfway down the previous panel is disorienting when the panels
      // are different lengths — unless the caller is on its way to something
      // further down, in which case scrolling to the top first is a fight.
      if (toTop) window.scrollTo({ top: 0, behavior: scrollBehavior() });
    },
    [],
  );

  /**
   * Open the queue at one particular order.
   *
   * The card does not exist at the moment of the click — the tab switch has to
   * commit and the queue has to render first. So the id is only recorded here,
   * and {@link OrdersPanel} does the scrolling from its own effect, which by
   * definition runs after its cards are in the document. Waiting on animation
   * frames instead was both a guess and a trap: `requestAnimationFrame` does
   * not fire in a backgrounded tab, so a seller who tapped an order and glanced
   * at another app came back to a queue that had never moved.
   */
  const [pendingOrder, setPendingOrder] = useState<string | null>(null);

  const openOrder = useCallback(
    (orderId: string) => {
      selectTab("orders", { toTop: false });
      setPendingOrder(orderId);
    },
    [selectTab],
  );

  const clearPendingOrder = useCallback(() => setPendingOrder(null), []);

  // The confirmation link opens in the mail client's tab, not this one. Re-ask
  // on the way back, and only while the answer can still change — otherwise a
  // seller who has just confirmed returns to a dashboard still asking them to.
  useEffect(() => {
    if (!token || seller === null || seller.email_verified) return;
    const recheck = () => {
      if (document.visibilityState !== "visible") return;
      sellerApi.me(token).then(setSeller).catch(() => {});
    };
    document.addEventListener("visibilitychange", recheck);
    window.addEventListener("focus", recheck);
    return () => {
      document.removeEventListener("visibilitychange", recheck);
      window.removeEventListener("focus", recheck);
    };
  }, [token, seller]);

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

  if (restoring) return <BootScreen label="Opening your store…" />;

  if (offline) {
    return (
      <OfflineScreen
        onRetry={() => {
          const stored = readSellerToken();
          if (stored) restore(stored);
          else setOffline(false);
        }}
        onSignOut={signOut}
      />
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
      onOpenOrder={openOrder}
      pendingOrder={pendingOrder}
      onPendingOrderHandled={clearPendingOrder}
      onStoreChanged={setStore}
      onSellerChanged={setSeller}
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
  onOpenOrder,
  pendingOrder,
  onPendingOrderHandled,
  onStoreChanged,
  onSellerChanged,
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
  onOpenOrder: (orderId: string) => void;
  /** An order the queue should scroll to and focus once it has rendered. */
  pendingOrder: string | null;
  onPendingOrderHandled: () => void;
  onStoreChanged: (store: Store) => void;
  onSellerChanged: (seller: Seller) => void;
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
    <AppShell
      title={store.name}
      status={{
        // is_open_now, not is_open: the chip answers "can a customer order
        // from me this minute", which the hours and any pause also decide.
        //
        // And it says *taking orders*, not *open*. "Open" is the switch on the
        // Store tab; this is the moment. One word for both had the chip reading
        // "Closed" beside a block reading "You're open" — see StorePanel, which
        // owns the same distinction from the other side.
        tone: store.is_open_now ? "live" : "neutral",
        label: store.is_open_now ? "Taking orders" : "Closed",
      }}
      email={seller.email}
      links={LINKS}
      tabs={withBadge}
      current={tab}
      onSelect={onSelectTab}
      onSignOut={onSignOut}
    >
      {!seller.email_verified && (
        <VerifyEmailBanner
          email={seller.email}
          gated="before you can open the store to customers"
          onResend={() => sellerApi.resendVerification(token)}
        />
      )}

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

      {tab === "overview" && (
        <OverviewPanel
          token={token}
          storeName={store.name}
          orders={orders.orders}
          onSelectTab={onSelectTab}
          onOpenOrder={onOpenOrder}
          onAuthError={onSignOut}
        />
      )}
      {tab === "orders" && (
        <OrdersPanel
          token={token}
          focusOrder={pendingOrder}
          onFocusOrderHandled={onPendingOrderHandled}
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
        <CatalogPanel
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
          emailVerified={seller.email_verified}
          onChanged={onStoreChanged}
          onAuthError={onSignOut}
        />
      )}
      {tab === "account" && (
        <ProfilePanel
          token={token}
          seller={seller}
          onChanged={onSellerChanged}
          onAuthError={onSignOut}
        />
      )}
    </AppShell>
  );
}
