"use client";

import { useEffect, useRef, useState } from "react";
import {
  Button,
  Notice,
  QuietButton,
  StatusChip,
  formatClock,
  formatRelative,
  scrollBehavior,
} from "@/components/developers/ui";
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

/**
 * What the seller is owed and how it arrives, in words rather than in the two
 * enum values the API happens to use. "paystack · pending" is a database row;
 * "Cash on delivery" is the thing the seller has to actually do.
 */
function paymentLine(order: Order): string {
  const momo = order.payment_method === "paystack";
  switch (order.payment_status) {
    case "paid":
      return momo ? "Paid by Mobile Money" : "Paid in cash";
    case "refunded":
      return "Refunded to the customer";
    case "failed":
      return momo ? "Mobile Money payment failed" : "Payment failed";
    default:
      return momo
        ? "Mobile Money — not paid yet"
        : `Cash on delivery — collect ${money(order.total)}`;
  }
}

const ACTIVE = (order: Order) =>
  order.status !== "delivered" && order.status !== "cancelled";

/** How many finished orders to show before asking. Long enough to check this
 *  morning's work, short enough that the queue stays the page. */
const HISTORY_STEP = 6;

export function OrdersPanel({
  token,
  orders,
  loading,
  error,
  lastUpdated,
  refreshing,
  focusOrder,
  onFocusOrderHandled,
  onRefresh,
  onAuthError,
  onActionError,
}: {
  token: string;
  orders: Order[];
  loading: boolean;
  error: string | null;
  lastUpdated: number | null;
  refreshing: boolean;
  /** An order the overview asked to open. Scrolled to and focused once its
   *  card is on screen; the panel says when it's done with it. */
  focusOrder?: string | null;
  onFocusOrderHandled?: () => void;
  onRefresh: () => void;
  onAuthError: () => void;
  onActionError: (message: string) => void;
}) {
  const [historyShown, setHistoryShown] = useState(HISTORY_STEP);

  const active = orders.filter(ACTIVE);
  const delivered = orders.filter((o) => o.status === "delivered");
  const cancelled = orders.filter((o) => o.status === "cancelled");

  // Which orders arrived since the last poll, so a new one can announce itself
  // instead of quietly appearing in a list nobody is staring at.
  //
  // The baseline is taken on the first *loaded* render, not the first render
  // full stop: orders start as an empty array, so seeding from that would mark
  // the entire queue as brand new every time the dashboard opens.
  const seen = useRef<Set<string> | null>(null);
  const [arrived, setArrived] = useState<Set<string>>(new Set());
  useEffect(() => {
    if (loading) return;
    const ids = new Set(orders.map((o) => o.id));
    if (seen.current === null) {
      seen.current = ids;
      return;
    }
    const fresh = new Set(
      orders
        .filter((order) => ACTIVE(order) && !seen.current!.has(order.id))
        .map((order) => order.id),
    );
    seen.current = ids;
    if (fresh.size === 0) return;
    setArrived(fresh);
    // Long enough to catch the eye on a glance back at the counter, short
    // enough that the queue isn't permanently green.
    const timer = window.setTimeout(() => setArrived(new Set()), 12000);
    return () => window.clearTimeout(timer);
  }, [orders, loading]);

  // Arriving from the overview's queue list. This runs from the panel that owns
  // the cards, so by the time it runs the card is in the document — no waiting,
  // no polling. If the order is old enough to still be behind "Show more", the
  // history is opened a step and the next render finds it.
  useEffect(() => {
    if (!focusOrder) return;
    const card = document.getElementById(`order-${focusOrder}`);
    if (!card) {
      const known = orders.some((order) => order.id === focusOrder);
      if (known && historyShown < orders.length) {
        setHistoryShown((shown) => shown + HISTORY_STEP);
        return;
      }
      // Not in this queue at all — it was delivered or cancelled out from
      // under the tap. Stop looking rather than hold the request open.
      onFocusOrderHandled?.();
      return;
    }
    card.scrollIntoView({ block: "center", behavior: scrollBehavior() });
    // Focus follows the scroll, so a keyboard carries on from the card it asked
    // for rather than from the top of the queue.
    card.focus({ preventScroll: true });
    onFocusOrderHandled?.();
  }, [focusOrder, orders, historyShown, onFocusOrderHandled]);

  if (loading) {
    return <OrdersSkeleton />;
  }

  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <p className="text-small font-bold text-ink">
          {active.length === 0
            ? "Nothing to work on"
            : `${active.length} order${active.length === 1 ? "" : "s"} to work on`}
        </p>
        <div className="flex items-center gap-1">
          {lastUpdated !== null && (
            <span className="text-micro text-muted">
              {refreshing ? "Checking…" : `Updated ${formatRelative(new Date(lastUpdated).toISOString())}`}
            </span>
          )}
          <QuietButton onClick={onRefresh} disabled={refreshing}>
            <Icon
              name="refresh"
              size={16}
              strokeWidth={2.2}
              className={refreshing ? "animate-spin motion-reduce:animate-none" : ""}
            />
            Refresh
          </QuietButton>
        </div>
      </div>

      {/* The queue's own announcement channel. Polite, and only the count —
          re-reading the whole list every 8 seconds would make it unusable. */}
      <p className="sr-only" role="status" aria-live="polite">
        {active.length} active {active.length === 1 ? "order" : "orders"}.
      </p>

      {error && (
        <div className="mt-5">
          <Notice
            tone="error"
            action={
              <QuietButton tone="danger" onClick={onRefresh} busy={refreshing}>
                Try again
              </QuietButton>
            }
          >
            {error}
          </Notice>
        </div>
      )}

      {orders.length === 0 ? (
        <div className="mt-6 rounded-card border border-dashed border-border px-6 py-12 text-center">
          <Icon
            name="package"
            size={26}
            strokeWidth={1.6}
            className="mx-auto text-muted"
          />
          <p className="mt-3 text-body font-extrabold text-ink">
            No orders yet
          </p>
          <p className="mx-auto mt-1.5 max-w-[42ch] text-small text-secondary">
            When a customer orders from you it lands here — you&rsquo;ll see it
            without refreshing. Accept it, prepare it, then mark it ready and
            we&rsquo;ll find a rider.
          </p>
        </div>
      ) : (
        <>
          {active.length > 0 ? (
            <ul className="mt-5 flex flex-col gap-4">
              {active.map((order) => (
                <li key={order.id}>
                  <OrderCard
                    token={token}
                    order={order}
                    isNew={arrived.has(order.id)}
                    onChanged={onRefresh}
                    onAuthError={onAuthError}
                    onActionError={onActionError}
                  />
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-5 rounded-card border border-dashed border-border px-6 py-8 text-center text-small text-secondary">
              You&rsquo;re all caught up. New orders appear here on their own.
            </p>
          )}

          <FinishedSection
            title="Delivered"
            orders={delivered}
            shown={historyShown}
            token={token}
            onAuthError={onAuthError}
            onActionError={onActionError}
            onRefresh={onRefresh}
          />
          <FinishedSection
            title="Cancelled"
            orders={cancelled}
            shown={historyShown}
            token={token}
            onAuthError={onAuthError}
            onActionError={onActionError}
            onRefresh={onRefresh}
          />

          {(delivered.length > historyShown || cancelled.length > historyShown) && (
            <div className="mt-6">
              <QuietButton onClick={() => setHistoryShown((n) => n + HISTORY_STEP)}>
                Show more finished orders
              </QuietButton>
            </div>
          )}
        </>
      )}
    </div>
  );
}

function FinishedSection({
  title,
  orders,
  shown,
  token,
  onAuthError,
  onActionError,
  onRefresh,
}: {
  title: string;
  orders: Order[];
  shown: number;
  token: string;
  onAuthError: () => void;
  onActionError: (message: string) => void;
  onRefresh: () => void;
}) {
  if (orders.length === 0) return null;
  return (
    <section className="mt-10">
      <h3 className="text-small font-extrabold text-ink">
        {title}{" "}
        <span className="font-semibold text-muted">({orders.length})</span>
      </h3>
      <ul className="mt-4 flex flex-col gap-4">
        {orders.slice(0, shown).map((order) => (
          <li key={order.id}>
            <OrderCard
              token={token}
              order={order}
              isNew={false}
              onChanged={onRefresh}
              onAuthError={onAuthError}
              onActionError={onActionError}
            />
          </li>
        ))}
      </ul>
    </section>
  );
}

/* ------------------------------------------------------------------ card --- */

type ActionKey = "accept" | "prepare" | "ready" | "cancel";

function OrderCard({
  token,
  order,
  isNew,
  onChanged,
  onAuthError,
  onActionError,
}: {
  token: string;
  order: Order;
  isNew: boolean;
  onChanged: () => void;
  onAuthError: () => void;
  onActionError: (message: string) => void;
}) {
  // Which action is running, not merely whether one is — a card holds two
  // buttons and "something is happening" on both of them says nothing.
  const [running, setRunning] = useState<ActionKey | null>(null);
  const [confirmCancel, setConfirmCancel] = useState(false);

  async function act(key: ActionKey, fn: (t: string, id: string) => Promise<Order>) {
    setRunning(key);
    try {
      await fn(token, order.id);
      setConfirmCancel(false);
      onChanged();
    } catch (caught) {
      if (caught instanceof ApiError && caught.isUnauthorized) onAuthError();
      else
        onActionError(
          caught instanceof ApiError
            ? caught.message
            : "That didn't go through. Try again.",
        );
    } finally {
      setRunning(null);
    }
  }

  const finished = !ACTIVE(order);

  return (
    <article
      // The overview's queue list scrolls here and moves focus here, so the
      // card needs a name to be found by and clearance from the sticky bar.
      id={`order-${order.id}`}
      tabIndex={-1}
      className={`scroll-mt-24 rounded-card border p-5 transition-colors duration-300 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-signal ${
        finished ? "border-divider" : "border-border"
      } ${
        isNew
          ? "border-signal bg-tint animate-[soma-fade-in_240ms_var(--ease-out-quart)] motion-reduce:animate-none"
          : "bg-surface"
      }`}
    >
      <div className="flex flex-wrap items-start justify-between gap-x-5 gap-y-2">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h4 className="text-body font-semibold text-ink">
              {order.recipient_name}
            </h4>
            <StatusChip tone={LIVE_TONE[order.status]}>
              {STATUS_LABEL[order.status]}
            </StatusChip>
          </div>
          <p className="mt-1 flex flex-wrap items-center gap-x-1.5 text-micro text-muted">
            <Icon name="clock" size={13} strokeWidth={2.2} aria-hidden="true" />
            <time dateTime={order.created_at} title={formatClock(order.created_at)}>
              {formatRelative(order.created_at)}
            </time>
          </p>
        </div>
        <p className="text-body font-bold text-ink">{money(order.total)}</p>
      </div>

      {/* Where it goes and who to call. Both are things the seller acts on, so
          both are on the card rather than one API field away. */}
      <div className="mt-3 flex flex-col gap-1.5">
        <p className="flex items-start gap-2 text-small text-secondary">
          <Icon
            name="pin"
            size={15}
            strokeWidth={2.2}
            aria-hidden="true"
            className="mt-0.5 flex-none text-slate"
          />
          <span className="min-w-0">{order.dropoff_address}</span>
        </p>
        <p className="flex items-center gap-2 text-small">
          <Icon
            name="phone"
            size={15}
            strokeWidth={2.2}
            aria-hidden="true"
            className="flex-none text-slate"
          />
          <a
            href={`tel:${order.recipient_phone.replace(/\s+/g, "")}`}
            className="font-semibold text-secondary underline decoration-border underline-offset-2 transition-colors duration-150 hover:text-ink hover:decoration-slate"
          >
            {order.recipient_phone}
          </a>
        </p>
      </div>

      <ul className="mt-4 divide-y divide-divider border-y border-divider">
        {order.items.map((line) => (
          <li
            key={line.id}
            className="flex items-center justify-between gap-3 py-2 text-small"
          >
            <span className="min-w-0 text-ink">
              <span className="font-semibold">{line.quantity}×</span> {line.name}
            </span>
            <span className="flex-none text-secondary">{money(line.line_total)}</span>
          </li>
        ))}
      </ul>

      <dl className="mt-3 flex flex-wrap gap-x-6 gap-y-1 text-micro text-muted">
        <div className="flex gap-1">
          <dt>Items</dt>
          <dd className="font-semibold text-secondary">
            {money(order.item_subtotal)}
          </dd>
        </div>
        <div className="flex gap-1">
          <dt>Delivery</dt>
          <dd className="font-semibold text-secondary">
            {money(order.delivery_fare)}
          </dd>
        </div>
        <div className="flex gap-1">
          <dt className="sr-only">Payment</dt>
          <dd className="font-semibold text-secondary">{paymentLine(order)}</dd>
        </div>
      </dl>

      {order.note && (
        <p className="mt-3 rounded-field bg-soft px-3 py-2 text-small text-secondary">
          &ldquo;{order.note}&rdquo;
        </p>
      )}

      <OrderActions
        order={order}
        running={running}
        act={act}
        confirmCancel={confirmCancel}
        setConfirmCancel={setConfirmCancel}
      />
    </article>
  );
}

function OrderActions({
  order,
  running,
  act,
  confirmCancel,
  setConfirmCancel,
}: {
  order: Order;
  running: ActionKey | null;
  act: (key: ActionKey, fn: (t: string, id: string) => Promise<Order>) => void;
  confirmCancel: boolean;
  setConfirmCancel: (value: boolean) => void;
}) {
  const advance: Partial<
    Record<OrderStatus, { key: ActionKey; label: string; fn: typeof sellerApi.accept }>
  > = {
    placed: { key: "accept", label: "Accept order", fn: sellerApi.accept },
    accepted: { key: "prepare", label: "Start preparing", fn: sellerApi.prepare },
    preparing: {
      key: "ready",
      label: "Mark ready — find a rider",
      fn: sellerApi.ready,
    },
  };

  const next = advance[order.status];
  const cancellable =
    order.status === "placed" ||
    order.status === "accepted" ||
    order.status === "preparing";

  if (order.status === "ready") {
    return (
      <p className="mt-4 flex items-center gap-2 text-small text-secondary">
        <span
          aria-hidden="true"
          className="h-1.5 w-1.5 flex-none rounded-full bg-signal"
        />
        Ready — we&rsquo;re finding a rider to collect it.
      </p>
    );
  }

  if (!next && !cancellable) return null;

  // Cancelling is the one thing here the customer feels and the seller can't
  // take back, so it asks — the same inline confirm the catalog uses for
  // delete, on the action that actually deserves it.
  if (confirmCancel) {
    return (
      <div className="mt-4 rounded-field border border-[#f0cfce] bg-[#fdf3f2] p-3.5">
        <p className="text-small font-semibold text-[#a3211e]">
          Cancel this order? {order.recipient_name} is told straight away
          {order.payment_status === "paid" ? " and refunded" : ""}. You can&rsquo;t
          undo it.
        </p>
        <div className="mt-3 flex flex-wrap gap-2">
          <Button
            type="button"
            variant="danger"
            busy={running === "cancel"}
            onClick={() => act("cancel", sellerApi.cancel)}
          >
            Yes, cancel it
          </Button>
          <QuietButton tone="danger" onClick={() => setConfirmCancel(false)}>
            Keep the order
          </QuietButton>
        </div>
      </div>
    );
  }

  return (
    <div className="mt-4 flex flex-wrap items-center gap-2">
      {next && (
        <Button
          type="button"
          busy={running === next.key}
          disabled={running !== null}
          onClick={() => act(next.key, next.fn)}
        >
          {next.label}
        </Button>
      )}
      {cancellable && (
        <QuietButton
          tone="danger"
          disabled={running !== null}
          onClick={() => setConfirmCancel(true)}
        >
          Cancel order
        </QuietButton>
      )}
    </div>
  );
}

/* -------------------------------------------------------------- skeleton --- */

/** Two card-shaped placeholders. A centred line of text tells the seller
 *  nothing about what is coming; this holds the shape so nothing jumps. */
function OrdersSkeleton() {
  return (
    <div className="flex flex-col gap-4">
      <p className="sr-only" role="status">
        Loading your orders…
      </p>
      <div aria-hidden="true" className="h-5 w-40 rounded-full bg-soft" />
      {[0, 1].map((i) => (
        <div key={i} aria-hidden="true" className="rounded-card border border-border p-5">
          <div className="flex items-center justify-between gap-4">
            <div className="h-4 w-36 rounded-full bg-soft" />
            <div className="h-4 w-20 rounded-full bg-soft" />
          </div>
          <div className="mt-3 h-3 w-24 rounded-full bg-softer" />
          <div className="mt-5 h-3 w-full rounded-full bg-softer" />
          <div className="mt-2.5 h-3 w-2/3 rounded-full bg-softer" />
          <div className="mt-5 h-12 w-40 rounded-button bg-soft" />
        </div>
      ))}
    </div>
  );
}
