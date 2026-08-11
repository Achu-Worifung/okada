"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, sellerApi, type Order } from "@/lib/seller-api";

/** Working the queue. Fast enough that a new order lands while you watch. */
const POLL_FOREGROUND = 8_000;
/** Elsewhere in the dashboard. Slow enough to be cheap, live enough to badge. */
const POLL_ELSEWHERE = 30_000;

/**
 * The store's order queue, polled for as long as the dashboard is open.
 *
 * This lives above the tabs on purpose. It used to live inside the Orders panel,
 * which the console mounts conditionally — so switching to Catalog unmounted the
 * panel, tore down the interval, and left the seller with no way to learn that
 * an order had arrived while they were editing a price.
 *
 * The other half of the same problem: an 8-second poll that never stops is a
 * request every 8 seconds on mobile data that is metered and often scarce. So
 * the interval knows two things — whether the browser tab is visible at all,
 * and whether the seller is actually looking at the queue — and it stops dead
 * when the tab is hidden, catching up the moment it comes back.
 */
export function useOrders({
  token,
  watching,
  onAuthError,
}: {
  token: string;
  /** True when the Orders tab is the one on screen. */
  watching: boolean;
  onAuthError: () => void;
}) {
  const [orders, setOrders] = useState<Order[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lastUpdated, setLastUpdated] = useState<number | null>(null);

  const authRef = useRef(onAuthError);
  authRef.current = onAuthError;
  // Guards against an overlapping poll landing out of order behind a manual
  // refresh the seller just triggered.
  const requestRef = useRef(0);

  const load = useCallback(
    async ({ silent = false }: { silent?: boolean } = {}) => {
      const seq = ++requestRef.current;
      if (!silent) setRefreshing(true);
      try {
        const list = await sellerApi.listOrders(token);
        if (seq !== requestRef.current) return;
        setOrders(list);
        setError(null);
        setLastUpdated(Date.now());
      } catch (caught) {
        if (seq !== requestRef.current) return;
        if (caught instanceof ApiError && caught.isUnauthorized) {
          authRef.current();
          return;
        }
        setError(
          caught instanceof ApiError && caught.code === "network_error"
            ? "Can't reach OkadaDrop right now. We'll keep trying — check your connection."
            : "Couldn't load your orders.",
        );
      } finally {
        if (seq === requestRef.current) {
          setRefreshing(false);
          setLoading(false);
        }
      }
    },
    [token],
  );

  useEffect(() => {
    let timer: number | undefined;

    const stop = () => {
      if (timer !== undefined) window.clearInterval(timer);
      timer = undefined;
    };

    const start = () => {
      stop();
      // A hidden tab is a seller who is somewhere else entirely. Polling it
      // spends their data on a screen nobody is looking at.
      if (document.hidden) return;
      timer = window.setInterval(
        () => void load({ silent: true }),
        watching ? POLL_FOREGROUND : POLL_ELSEWHERE,
      );
    };

    const onVisibility = () => {
      if (!document.hidden) void load({ silent: true });
      start();
    };

    void load({ silent: true });
    start();
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      stop();
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [load, watching]);

  return {
    orders,
    loading,
    refreshing,
    error,
    lastUpdated,
    refresh: useCallback(() => void load(), [load]),
    setError,
  };
}
