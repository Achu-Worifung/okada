"use client";

/**
 * The board's live channel.
 *
 * One socket per console session, carrying every rider position and job event
 * for this fleet. The board cannot poll: sixty riders heartbeating every few
 * seconds is sixty positions a second, and a dispatcher watching a map wants
 * the dot to move rather than jump every fifteen seconds.
 *
 * **It degrades rather than breaks.** A socket that cannot connect — a proxy
 * that strips upgrades, a deployment with no Redis, a bad connection in Accra —
 * leaves `connected` false, and the board keeps its `useLiveQuery` polling.
 * Slower, complete, and honest about which it is.
 *
 * The credential is a ticket, never the session: a WebSocket URL lands in
 * browser history, proxy logs and the `Referer` of whatever the page opens
 * next. See app/api/ws-ticket/route.ts.
 *
 * This is the one console connection that does **not** go through the Next
 * proxy, because a route handler cannot perform an upgrade. The ticket is
 * what makes that safe: it carries its own tenant, expires in a minute, and
 * works exactly once.
 */

import { useEffect, useRef, useState } from "react";
import { API_BASE_URL } from "@/lib/api";
import { sessionApi } from "@/lib/fleet-api";

/** What the backend publishes on `t:{tenant}:fleet`. */
export type FleetEvent =
  | {
      type: "rider_location";
      rider_id: string;
      lat: number;
      lng: number;
      delivery_id: string | null;
    }
  | { type: "rider_presence"; rider_id: string; online: boolean }
  | {
      type: "event";
      delivery_id: string;
      status: string;
      rider_id: string | null;
      note: string | null;
      created_at: string | null;
    };

/** Back off on repeated failures rather than hammering a server that is down. */
const RETRY_MS = [1_000, 2_000, 5_000, 10_000, 30_000];

export function useFleetSocket(onEvent: (event: FleetEvent) => void) {
  const [connected, setConnected] = useState(false);
  // The callback changes on every render of a board holding state; keeping it
  // in a ref means the socket is not torn down and rebuilt each time.
  const handler = useRef(onEvent);
  handler.current = onEvent;

  useEffect(() => {
    let alive = true;
    let socket: WebSocket | null = null;
    let timer: ReturnType<typeof setTimeout> | null = null;
    let attempt = 0;

    async function connect() {
      if (!alive) return;
      let ticket: string;
      try {
        ticket = (await sessionApi.wsTicket()).ticket;
      } catch {
        // No ticket, no socket. Includes the deployment with no Redis, which
        // answers a clear error rather than a 500 — but either way the board
        // falls back to polling and says so.
        return retry();
      }
      if (!alive) return;

      // Straight to the backend, not through the Next proxy: a route handler
      // cannot perform a WebSocket upgrade. That is precisely what the ticket
      // is for — it authenticates on its own, so this connection needs no
      // cookie and is not same-origin. The session token still never appears
      // in a URL, which was the point.
      const url = new URL(`${API_BASE_URL}/fleet/ws`);
      url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
      url.searchParams.set("ticket", ticket);

      socket = new WebSocket(url);
      socket.onopen = () => {
        if (!alive) return;
        attempt = 0;
        setConnected(true);
      };
      socket.onmessage = (message) => {
        try {
          handler.current(JSON.parse(message.data) as FleetEvent);
        } catch {
          // A frame we cannot parse is a frame we ignore. The board's polled
          // state is still correct, so there is nothing to recover.
        }
      };
      socket.onclose = () => {
        if (!alive) return;
        setConnected(false);
        retry();
      };
      socket.onerror = () => socket?.close();
    }

    function retry() {
      if (!alive) return;
      const wait = RETRY_MS[Math.min(attempt, RETRY_MS.length - 1)];
      attempt += 1;
      timer = setTimeout(connect, wait);
    }

    connect();
    return () => {
      alive = false;
      if (timer) clearTimeout(timer);
      socket?.close();
    };
  }, []);

  return { connected };
}
