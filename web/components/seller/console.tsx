"use client";

import { useCallback, useEffect, useState } from "react";
import { SellerAuthPanel } from "@/components/seller/auth-panel";
import { ItemsPanel } from "@/components/seller/items-panel";
import { OrdersPanel } from "@/components/seller/orders-panel";
import { StorePanel } from "@/components/seller/store-panel";
import { Notice } from "@/components/developers/ui";
import { Icon } from "@/components/icons";
import {
  API_BASE_URL,
  ApiError,
  readSellerToken,
  sellerApi,
  writeSellerToken,
  type Seller,
  type SellerAuthResponse,
  type Store,
  type StoreItem,
} from "@/lib/seller-api";

type Tab = "orders" | "catalog" | "store";

/**
 * The seller dashboard.
 *
 * Entirely client-side, like the developer portal: the token lives in this
 * browser and every request goes straight to the OkadaDrop API, so the Next
 * server never sees a credential and the page ships as static HTML.
 */
export function SellerConsole() {
  const [token, setToken] = useState<string | null>(null);
  const [seller, setSeller] = useState<Seller | null>(null);
  const [store, setStore] = useState<Store | null>(null);
  const [items, setItems] = useState<StoreItem[]>([]);
  // Until the stored token has been read and verified we render neither view —
  // flashing the sign-in form at a signed-in seller on every reload is worse
  // than a moment of nothing.
  const [restoring, setRestoring] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("orders");

  const signOut = useCallback(() => {
    writeSellerToken(null);
    setToken(null);
    setSeller(null);
    setStore(null);
    setItems([]);
  }, []);

  const load = useCallback(async (active: string) => {
    const [me, store, items] = await Promise.all([
      sellerApi.me(active),
      sellerApi.getStore(active),
      sellerApi.listItems(active),
    ]);
    setSeller(me);
    setStore(store);
    setItems(items);
  }, []);

  useEffect(() => {
    const stored = readSellerToken();
    if (!stored) {
      setRestoring(false);
      return;
    }
    let cancelled = false;
    load(stored)
      .then(() => {
        if (!cancelled) setToken(stored);
      })
      .catch((caught) => {
        if (cancelled) return;
        if (caught instanceof ApiError && caught.isUnauthorized) writeSellerToken(null);
        else setError(caught instanceof ApiError ? caught.message : null);
      })
      .finally(() => {
        if (!cancelled) setRestoring(false);
      });
    return () => {
      cancelled = true;
    };
  }, [load]);

  const refreshItems = useCallback(async () => {
    if (!token) return;
    try {
      setItems(await sellerApi.listItems(token));
    } catch (caught) {
      if (caught instanceof ApiError && caught.isUnauthorized) signOut();
      else setError(caught instanceof ApiError ? caught.message : null);
    }
  }, [token, signOut]);

  function onAuthenticated(auth: SellerAuthResponse) {
    writeSellerToken(auth.access_token);
    setToken(auth.access_token);
    setSeller(auth.seller);
    setError(null);
    // Pull the store + catalog for the freshly signed-in session.
    load(auth.access_token).catch(() => {});
  }

  if (restoring) {
    return (
      <p className="py-12 text-center text-small text-muted" role="status">
        Loading your store…
      </p>
    );
  }

  if (!token || !seller || !store) {
    return (
      <>
        {error && (
          <div className="mx-auto mb-6 max-w-[26rem]">
            <Notice tone="error">{error}</Notice>
          </div>
        )}
        <SellerAuthPanel onAuthenticated={onAuthenticated} />
      </>
    );
  }

  const tabs: { id: Tab; label: string }[] = [
    { id: "orders", label: "Orders" },
    { id: "catalog", label: "Catalog" },
    { id: "store", label: "Store" },
  ];

  return (
    <div>
      <header className="flex flex-wrap items-start justify-between gap-x-6 gap-y-4 border-b border-border pb-7">
        <div className="min-w-0">
          <h2 className="text-h3 text-ink">{store.name}</h2>
          <p className="mt-1 break-all text-small text-secondary">{seller.email}</p>
        </div>
        <button
          type="button"
          onClick={signOut}
          className="inline-flex items-center gap-2 py-2 text-small font-bold text-secondary transition-colors duration-150 hover:text-ink"
        >
          <Icon name="logout" size={17} strokeWidth={2} />
          Sign out
        </button>
      </header>

      {error && (
        <div className="mt-6">
          <Notice tone="error">{error}</Notice>
        </div>
      )}

      <nav
        role="tablist"
        aria-label="Dashboard sections"
        className="mt-8 flex gap-1 rounded-field bg-soft p-1"
      >
        {tabs.map((t) => (
          <button
            key={t.id}
            role="tab"
            type="button"
            aria-selected={tab === t.id}
            onClick={() => setTab(t.id)}
            className={`h-10 flex-1 rounded-[10px] text-small font-bold transition-colors duration-150 ${
              tab === t.id ? "bg-surface text-ink" : "text-secondary hover:text-ink"
            }`}
          >
            {t.label}
          </button>
        ))}
      </nav>

      <div className="mt-8">
        {tab === "orders" && <OrdersPanel token={token} onAuthError={signOut} />}
        {tab === "catalog" && (
          <ItemsPanel
            token={token}
            items={items}
            onChanged={refreshItems}
            onAuthError={signOut}
          />
        )}
        {tab === "store" && (
          <StorePanel
            token={token}
            store={store}
            onChanged={setStore}
            onAuthError={signOut}
          />
        )}
      </div>

      <p className="mt-12 border-t border-divider pt-6 text-micro text-muted">
        Talking to <code className="font-mono">{API_BASE_URL}</code>
      </p>
    </div>
  );
}
