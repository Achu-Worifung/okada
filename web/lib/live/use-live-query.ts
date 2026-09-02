"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError } from "@/lib/api";

/** Working a queue. Fast enough that new work lands while you watch. */
export const POLL_FOREGROUND = 8_000;
/** Elsewhere in the console. Slow enough to be cheap, live enough to badge. */
export const POLL_ELSEWHERE = 30_000;

export type LiveQuery<T> = {
  data: T | null;
  /** True until the first response, whatever it is. */
  loading: boolean;
  /** True while a *visible* refresh is in flight; silent polls don't set it. */
  refreshing: boolean;
  error: string | null;
  lastUpdated: number | null;
  refresh: () => void;
  setError: (message: string | null) => void;
};

/**
 * Poll one endpoint for as long as the console is open, and stop when nobody
 * is looking.
 *
 * Generalised from the seller dashboard's order queue, which was the best
 * data-fetching code in the old codebase and solved three problems worth
 * keeping:
 *
 * **It lives above the tabs.** The original hook started inside the panel that
 * rendered the queue, and the console mounts panels conditionally — so
 * switching tabs tore down the interval and the operator never learned that
 * something had arrived while they were editing a price. Hoisting the poll out
 * of the panel is the fix, and the `watching` flag is what lets one hook serve
 * both cases: fast while its screen is up, slow but alive when it is not.
 *
 * **It stops dead on a hidden tab.** An 8-second poll that never stops is a
 * request every 8 seconds on mobile data that is metered and often scarce —
 * which, for a fleet dispatcher in Accra on a phone, is the normal case. The
 * interval knows whether the tab is visible and catches up the moment it comes
 * back.
 *
 * **Responses can't land out of order.** Every request takes a sequence number
 * and a stale response is discarded. Without this, a slow poll returning behind
 * a manual refresh silently overwrites newer data with older — the kind of bug
 * that looks like a backend fault and isn't.
 *
 * The WebSocket in `use-fleet-socket` is the primary liveness for the board;
 * this covers everything else, and is the board's fallback when a socket can't
 * be established.
 */
export function useLiveQuery<T>({
  fetcher,
  watching = true,
  enabled = true,
  onAuthError,
  errorMessage = "Couldn't load that just now.",
  intervals,
}: {
  /** Does one request. Kept stable by the caller (`useCallback`). */
  fetcher: () => Promise<T>;
  /** True when this data is the thing on screen. Governs the interval. */
  watching?: boolean;
  /** False parks the poll entirely — no session yet, wrong tenant, etc. */
  enabled?: boolean;
  /** Called on a 401 so the console can end the session once, centrally. */
  onAuthError?: () => void;
  errorMessage?: string;
  intervals?: { foreground?: number; background?: number };
}): LiveQuery<T> {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lastUpdated, setLastUpdated] = useState<number | null>(null);

  // Held in refs so changing a handler doesn't restart the interval.
  const authRef = useRef(onAuthError);
  authRef.current = onAuthError;
  const messageRef = useRef(errorMessage);
  messageRef.current = errorMessage;
  const requestRef = useRef(0);

  const load = useCallback(
    async ({ silent = false }: { silent?: boolean } = {}) => {
      const seq = ++requestRef.current;
      if (!silent) setRefreshing(true);
      try {
        const result = await fetcher();
        if (seq !== requestRef.current) return;
        setData(result);
        setError(null);
        setLastUpdated(Date.now());
      } catch (caught) {
        if (seq !== requestRef.current) return;
        if (caught instanceof ApiError && caught.isUnauthorized) {
          authRef.current?.();
          return;
        }
        setError(
          caught instanceof ApiError && caught.code === "network_error"
            ? "Can't reach the server right now. We'll keep trying — check your connection."
            : messageRef.current,
        );
      } finally {
        if (seq === requestRef.current) {
          setRefreshing(false);
          setLoading(false);
        }
      }
    },
    [fetcher],
  );

  const foreground = intervals?.foreground ?? POLL_FOREGROUND;
  const background = intervals?.background ?? POLL_ELSEWHERE;

  useEffect(() => {
    if (!enabled) return;
    let timer: number | undefined;

    const stop = () => {
      if (timer !== undefined) window.clearInterval(timer);
      timer = undefined;
    };

    const start = () => {
      stop();
      // A hidden tab is an operator who is somewhere else entirely. Polling it
      // spends their data on a screen nobody is looking at.
      if (document.hidden) return;
      timer = window.setInterval(
        () => void load({ silent: true }),
        watching ? foreground : background,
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
  }, [load, watching, enabled, foreground, background]);

  return {
    data,
    loading,
    refreshing,
    error,
    lastUpdated,
    refresh: useCallback(() => void load(), [load]),
    setError,
  };
}
