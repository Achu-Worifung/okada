"use client";

import { useCallback, useEffect, useState } from "react";
import { AreaChart, BarList, ColumnChart, type Point } from "@/components/seller/charts";
import { Notice, QuietButton, StatusChip } from "@/components/developers/ui";
import { Icon } from "@/components/icons";
import type { IconName } from "@/content/site";
import {
  ApiError,
  sellerApi,
  type Order,
  type OrderStatus,
  type SellerStats,
} from "@/lib/seller-api";

const STATUS_LABEL: Record<OrderStatus, string> = {
  placed: "New",
  accepted: "Accepted",
  preparing: "Preparing",
  ready: "Finding rider",
  out_for_delivery: "Out for delivery",
  delivered: "Delivered",
  cancelled: "Cancelled",
};

/** Money the way a seller reads it: exact when small, rounded when it isn't. */
function money(value: number): string {
  if (value >= 1000) {
    return `GH₵ ${Math.round(value).toLocaleString("en-GH")}`;
  }
  return `GH₵ ${value.toFixed(2)}`;
}

function greeting(): string {
  const hour = new Date().getHours();
  if (hour < 12) return "Good morning";
  if (hour < 17) return "Good afternoon";
  return "Good evening";
}

/** "2026-08" → "Aug". The axis has no room for the year, and every point in
 *  the window is within twelve months, so the year is never the question. */
function monthLabel(key: string): string {
  const [year, month] = key.split("-").map(Number);
  return new Date(year, month - 1, 1).toLocaleDateString("en-GH", {
    month: "short",
  });
}

function dayLabel(iso: string): string {
  return new Date(`${iso}T00:00:00`).toLocaleDateString("en-GH", {
    day: "numeric",
    month: "short",
  });
}

/**
 * The dashboard's opening screen: how the store is doing, before the seller has
 * asked anything.
 *
 * Every other tab is a place to *do* something — work the queue, edit a price,
 * open the store. This one exists to answer the question a shop owner actually
 * arrives with, which is whether today is going well, and to put the two things
 * that need a decision (orders waiting, stock running out) in front of them
 * before they have to go looking.
 */
export function OverviewPanel({
  token,
  storeName,
  orders,
  onSelectTab,
  onAuthError,
}: {
  token: string;
  storeName: string;
  /** Already polled above the tabs — no second request for the same rows. */
  orders: Order[];
  onSelectTab: (tab: "orders" | "catalog") => void;
  onAuthError: () => void;
}) {
  const [stats, setStats] = useState<SellerStats | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    try {
      setStats(await sellerApi.stats(token));
      setError(null);
    } catch (caught) {
      if (caught instanceof ApiError && caught.isUnauthorized) {
        onAuthError();
        return;
      }
      setError(
        caught instanceof ApiError && caught.code === "network_error"
          ? "Can't reach OkadaDrop right now. Check your connection."
          : "Couldn't load your figures.",
      );
    } finally {
      setLoading(false);
    }
  }, [token, onAuthError]);

  useEffect(() => {
    void load();
  }, [load]);

  if (loading) return <OverviewSkeleton />;

  if (!stats) {
    return (
      <Notice
        tone="error"
        action={<QuietButton onClick={() => void load()}>Try again</QuietButton>}
      >
        {error ?? "Couldn't load your figures."}
      </Notice>
    );
  }

  const waiting = orders.filter(
    (order) => order.status !== "delivered" && order.status !== "cancelled",
  );

  const revenueSeries: Point[] = stats.revenue_by_month.map((point) => ({
    label: monthLabel(point.month),
    value: point.total,
    caption: monthLabel(point.month),
  }));
  const orderSeries: Point[] = stats.orders_by_day.map((point) => ({
    label: dayLabel(point.day),
    value: point.orders,
    caption: dayLabel(point.day),
  }));

  const mix = (Object.entries(stats.status_breakdown) as [OrderStatus, number][])
    .filter(([, count]) => count > 0)
    .sort((a, b) => b[1] - a[1])
    .map(([status, count]) => ({ label: STATUS_LABEL[status], value: count }));

  return (
    <div className="flex flex-col gap-6">
      <header>
        <h2 className="text-h3 text-ink">{greeting()}</h2>
        <p className="mt-1 text-body text-secondary">
          {stats.orders.total === 0
            ? `${storeName} hasn't taken an order yet. Everything here fills in once it does.`
            : `Here's how ${storeName} is doing.`}
        </p>
      </header>

      {/* What needs a decision, before anything that is merely interesting. */}
      {waiting.length > 0 && (
        <Notice
          tone="info"
          icon="package"
          action={
            <QuietButton onClick={() => onSelectTab("orders")}>
              Open the queue
            </QuietButton>
          }
        >
          {waiting.length === 1
            ? "1 order is waiting on you."
            : `${waiting.length} orders are waiting on you.`}
        </Notice>
      )}

      <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
        <StatTile
          label="Today"
          value={money(stats.revenue.today)}
          hint={`${stats.orders.today} order${stats.orders.today === 1 ? "" : "s"}`}
          icon="wallet"
        />
        <StatTile
          label="This month"
          value={money(stats.revenue.month)}
          change={stats.revenue.change}
          icon="receipt"
        />
        <StatTile
          label="Orders"
          value={String(stats.orders.total)}
          hint={`${stats.orders.active} in progress`}
          icon="package"
        />
        <StatTile
          label="On sale"
          value={String(stats.catalog.items)}
          hint={
            stats.catalog.variants > 0
              ? `${stats.catalog.variants} option${stats.catalog.variants === 1 ? "" : "s"}`
              : stats.catalog.hidden > 0
                ? `${stats.catalog.hidden} hidden`
                : undefined
          }
          icon="grid"
        />
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Panel
          className="lg:col-span-2"
          title="Takings"
          note="Last 12 months"
          aside={
            <span className="text-small font-bold tabular-nums text-ink">
              {money(stats.revenue.all_time)}
              <span className="ml-1.5 font-semibold text-muted">all time</span>
            </span>
          }
        >
          <AreaChart points={revenueSeries} format={money} />
          <p className="mt-3 text-micro text-muted">
            What the shop itself earned — the delivery fare on each order is the
            rider&rsquo;s and ours, so it isn&rsquo;t counted here.
          </p>
        </Panel>

        <Panel title="Order mix" note="All time">
          <BarList rows={mix} empty="No orders yet." />
        </Panel>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Panel className="lg:col-span-2" title="Orders" note="Last 14 days">
          <ColumnChart points={orderSeries} />
        </Panel>

        <Panel title="Best sellers" note="By takings">
          <BarList
            rows={stats.top_items.map((item) => ({
              label: item.name,
              note: item.option || undefined,
              value: item.revenue,
              display: money(item.revenue),
            }))}
            empty="Nothing sold yet."
          />
        </Panel>
      </div>

      {stats.low_stock.length > 0 && (
        <Panel
          title="Running out"
          note={`At or below your threshold`}
          aside={
            <QuietButton onClick={() => onSelectTab("catalog")}>
              Edit stock
            </QuietButton>
          }
        >
          <ul className="flex flex-col gap-2.5">
            {stats.low_stock.map((row) => (
              <li
                key={row.variant_id}
                className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1"
              >
                <span className="min-w-0 truncate text-small font-semibold text-ink">
                  {row.name}
                  {row.option && (
                    <span className="font-medium text-muted"> · {row.option}</span>
                  )}
                </span>
                {/* The count is written out, not just coloured: red alone is
                    not something every reader can act on. */}
                <span
                  className={`flex-none text-small font-bold tabular-nums ${
                    row.stock === 0 ? "text-[#a3211e]" : "text-ink"
                  }`}
                >
                  {row.stock === 0 ? "Sold out" : `${row.stock} left`}
                </span>
              </li>
            ))}
          </ul>
        </Panel>
      )}

      <Panel
        title="Latest orders"
        aside={
          <QuietButton onClick={() => onSelectTab("orders")}>See all</QuietButton>
        }
      >
        {orders.length === 0 ? (
          <p className="py-6 text-center text-small text-muted">
            Nothing yet. Orders land here the moment a customer places one.
          </p>
        ) : (
          <ul className="flex flex-col divide-y divide-divider">
            {orders.slice(0, 5).map((order) => (
              <li
                key={order.id}
                className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1.5 py-3 first:pt-0 last:pb-0"
              >
                <span className="flex min-w-0 items-center gap-2.5">
                  <span className="min-w-0 truncate text-small font-semibold text-ink">
                    {order.recipient_name}
                  </span>
                  <StatusChip
                    tone={
                      order.status === "cancelled"
                        ? "revoked"
                        : order.status === "delivered"
                          ? "neutral"
                          : "live"
                    }
                  >
                    {STATUS_LABEL[order.status]}
                  </StatusChip>
                </span>
                <span className="flex-none text-small font-bold tabular-nums text-ink">
                  {money(order.item_subtotal)}
                </span>
              </li>
            ))}
          </ul>
        )}
      </Panel>

      {error && <Notice tone="error">{error}</Notice>}
    </div>
  );
}

/* ------------------------------------------------------------- pieces --- */

function Panel({
  title,
  note,
  aside,
  className = "",
  children,
}: {
  title: string;
  note?: string;
  aside?: React.ReactNode;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <section
      className={`rounded-card border border-border bg-surface p-5 ${className}`}
    >
      <div className="mb-4 flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <h3 className="text-small font-extrabold text-ink">
          {title}
          {note && (
            <span className="ml-2 font-semibold text-muted">{note}</span>
          )}
        </h3>
        {aside}
      </div>
      {children}
    </section>
  );
}

function StatTile({
  label,
  value,
  hint,
  change,
  icon,
}: {
  label: string;
  value: string;
  hint?: string;
  /** Percentage against the same slice of last month. null when there is no
   *  previous month to compare against — which is not a 0% change. */
  change?: number | null;
  icon: IconName;
}) {
  const rising = (change ?? 0) >= 0;
  return (
    <div className="rounded-card border border-border bg-surface p-4">
      <div className="flex items-center justify-between gap-2">
        <span className="text-micro font-bold uppercase tracking-[0.04em] text-muted">
          {label}
        </span>
        <Icon name={icon} size={16} strokeWidth={2} className="flex-none text-slate" />
      </div>
      <p className="mt-2 truncate text-title font-extrabold tabular-nums text-ink">
        {value}
      </p>
      {typeof change === "number" ? (
        <p
          className={`mt-1 text-micro font-bold tabular-nums ${
            rising ? "text-tint-ink" : "text-[#a3211e]"
          }`}
        >
          {/* Direction is written as a sign as well as a colour, and the
              comparison is named — "up 12%" against what is the whole point. */}
          {rising ? "▲" : "▼"} {Math.abs(change).toFixed(1)}% vs last month
        </p>
      ) : (
        hint && <p className="mt-1 text-micro font-semibold text-muted">{hint}</p>
      )}
    </div>
  );
}

/**
 * The shape of the page, drawn in grey while the figures load.
 *
 * A skeleton rather than a spinner because this screen is mostly layout: the
 * blocks land where the real ones will, so nothing jumps when they arrive.
 */
function OverviewSkeleton() {
  return (
    <div className="flex flex-col gap-6" aria-hidden="true">
      <div className="h-8 w-56 rounded-full bg-soft" />
      <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
        {[0, 1, 2, 3].map((key) => (
          <div key={key} className="h-[104px] rounded-card border border-border" />
        ))}
      </div>
      <div className="grid gap-4 lg:grid-cols-3">
        <div className="h-64 rounded-card border border-border lg:col-span-2" />
        <div className="h-64 rounded-card border border-border" />
      </div>
      <p className="sr-only" role="status">
        Loading your figures…
      </p>
    </div>
  );
}
