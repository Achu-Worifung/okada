"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Button, Notice, StatusChip, formatDate } from "@/components/developers/ui";
import { Icon } from "@/components/icons";
import {
  ApiError,
  sellerApi,
  type Order,
  type OrderStatus,
} from "@/lib/seller-api";

const money = (n: number) => `GH₵ ${n.toFixed(2)}`;

const STATUS_LABEL: Record<OrderStatus, string> = {
  placed: "New",
  accepted: "Accepted",
  preparing: "Preparing",
  ready: "Finding rider",
  out_for_delivery: "Out for delivery",
  delivered: "Delivered",
  cancelled: "Cancelled",
};

const LIVE_TONE: Record<OrderStatus, "live" | "neutral" | "revoked"> = {
  placed: "live",
  accepted: "live",
  preparing: "live",
  ready: "live",
  out_for_delivery: "live",
  delivered: "neutral",
  cancelled: "revoked",
};

/** The store's incoming order queue, polled live while the tab is open. */
export function OrdersPanel({
  token,
  onAuthError,
}: {
  token: string;
  onAuthError: () => void;
}) {
  const [orders, setOrders] = useState<Order[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    try {
      const list = await sellerApi.listOrders(token);
      setOrders(list);
      setError(null);
    } catch (caught) {
      if (caught instanceof ApiError && caught.isUnauthorized) onAuthError();
      else setError(caught instanceof ApiError ? caught.message : "Could not load orders.");
    } finally {
      setLoading(false);
    }
  }, [token, onAuthError]);

  // Poll every 8s so a new order appears without the seller reloading. A ref
  // holds the latest loader so the interval isn't torn down and recreated.
  const loadRef = useRef(load);
  loadRef.current = load;
  useEffect(() => {
    loadRef.current();
    const id = window.setInterval(() => loadRef.current(), 8000);
    return () => window.clearInterval(id);
  }, []);

  const active = orders.filter(
    (o) => o.status !== "delivered" && o.status !== "cancelled",
  );
  const done = orders.filter(
    (o) => o.status === "delivered" || o.status === "cancelled",
  );

  return (
    <section>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-h3 text-ink">Orders</h2>
        <button
          type="button"
          onClick={() => load()}
          className="inline-flex items-center gap-2 py-2 text-small font-bold text-secondary transition-colors duration-150 hover:text-ink"
        >
          <Icon name="refresh" size={16} strokeWidth={2.2} />
          Refresh
        </button>
      </div>

      {error && (
        <div className="mt-5">
          <Notice tone="error">{error}</Notice>
        </div>
      )}

      {loading ? (
        <p className="py-10 text-center text-small text-muted" role="status">
          Loading orders…
        </p>
      ) : orders.length === 0 ? (
        <div className="mt-6 rounded-card border border-dashed border-border px-6 py-10 text-center">
          <Icon name="package" size={26} strokeWidth={1.6} className="mx-auto text-muted" />
          <p className="mt-3 text-body font-extrabold text-ink">No orders yet</p>
          <p className="mx-auto mt-1.5 max-w-[40ch] text-small text-secondary">
            When a customer places an order it appears here. Accept it, prepare
            it, then mark it ready — we find a rider and handle delivery.
          </p>
        </div>
      ) : (
        <>
          <div className="mt-6 flex flex-col gap-4">
            {active.map((order) => (
              <OrderCard
                key={order.id}
                token={token}
                order={order}
                onChanged={load}
                onError={(caught) => {
                  if (caught instanceof ApiError && caught.isUnauthorized) onAuthError();
                  else setError(caught instanceof ApiError ? caught.message : "Action failed.");
                }}
              />
            ))}
          </div>

          {done.length > 0 && (
            <>
              <h3 className="mt-10 text-small font-bold uppercase tracking-[0.06em] text-muted">
                Completed
              </h3>
              <div className="mt-4 flex flex-col gap-4">
                {done.map((order) => (
                  <OrderCard
                    key={order.id}
                    token={token}
                    order={order}
                    onChanged={load}
                    onError={() => {}}
                  />
                ))}
              </div>
            </>
          )}
        </>
      )}
    </section>
  );
}

function OrderCard({
  token,
  order,
  onChanged,
  onError,
}: {
  token: string;
  order: Order;
  onChanged: () => void;
  onError: (caught: unknown) => void;
}) {
  const [busy, setBusy] = useState(false);

  async function act(fn: (t: string, id: string) => Promise<Order>) {
    setBusy(true);
    try {
      await fn(token, order.id);
      onChanged();
    } catch (caught) {
      onError(caught);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="rounded-card border border-border p-5">
      <div className="flex flex-wrap items-start justify-between gap-x-5 gap-y-2">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <p className="text-body font-semibold text-ink">
              {order.recipient_name}
            </p>
            <StatusChip tone={LIVE_TONE[order.status]}>
              {STATUS_LABEL[order.status]}
            </StatusChip>
          </div>
          <p className="mt-1 text-micro text-muted">
            {formatDate(order.created_at)} · {order.dropoff_address}
          </p>
        </div>
        <p className="text-body font-bold text-ink">{money(order.total)}</p>
      </div>

      <ul className="mt-4 divide-y divide-divider border-y border-divider">
        {order.items.map((line) => (
          <li key={line.id} className="flex items-center justify-between gap-3 py-2 text-small">
            <span className="text-ink">
              {line.quantity}× {line.name}
            </span>
            <span className="text-secondary">{money(line.line_total)}</span>
          </li>
        ))}
      </ul>

      <dl className="mt-3 flex flex-wrap gap-x-6 gap-y-1 text-micro text-muted">
        <div className="flex gap-1">
          <dt>Items</dt>
          <dd className="font-semibold text-secondary">{money(order.item_subtotal)}</dd>
        </div>
        <div className="flex gap-1">
          <dt>Delivery</dt>
          <dd className="font-semibold text-secondary">{money(order.delivery_fare)}</dd>
        </div>
        <div className="flex gap-1">
          <dt>Payment</dt>
          <dd className="font-semibold text-secondary">
            {order.payment_method} · {order.payment_status}
          </dd>
        </div>
      </dl>

      {order.note && (
        <p className="mt-3 rounded-field bg-soft px-3 py-2 text-small text-secondary">
          “{order.note}”
        </p>
      )}

      <OrderActions order={order} busy={busy} act={act} />
    </div>
  );
}

function OrderActions({
  order,
  busy,
  act,
}: {
  order: Order;
  busy: boolean;
  act: (fn: (t: string, id: string) => Promise<Order>) => void;
}) {
  const cancel = (
    <Button type="button" variant="danger" busy={busy} onClick={() => act(sellerApi.cancel)}>
      Cancel
    </Button>
  );

  switch (order.status) {
    case "placed":
      return (
        <div className="mt-4 flex flex-wrap gap-2">
          <Button type="button" busy={busy} onClick={() => act(sellerApi.accept)}>
            Accept order
          </Button>
          {cancel}
        </div>
      );
    case "accepted":
      return (
        <div className="mt-4 flex flex-wrap gap-2">
          <Button type="button" busy={busy} onClick={() => act(sellerApi.prepare)}>
            Start preparing
          </Button>
          {cancel}
        </div>
      );
    case "preparing":
      return (
        <div className="mt-4 flex flex-wrap gap-2">
          <Button type="button" busy={busy} onClick={() => act(sellerApi.ready)}>
            Mark ready — find a rider
          </Button>
          {cancel}
        </div>
      );
    case "ready":
      return (
        <p className="mt-4 text-small text-secondary">
          Ready — finding a rider to collect it.
        </p>
      );
    default:
      return null;
  }
}
