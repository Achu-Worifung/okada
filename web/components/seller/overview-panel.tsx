"use client";

import { useCallback, useEffect, useState } from "react";
import { AreaChart, BarList, ColumnChart, type Point } from "@/components/seller/charts";
import {
  formatClock,
  formatRelative,
  Notice,
  QuietButton,
  StatusChip,
} from "@/components/developers/ui";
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

const CURRENCY = "GH₵";

/**
 * The figure alone — no symbol.
 *
 * Money the way a seller reads it: exact when small, rounded when it isn't. A
 * stat tile sets the symbol at label size and the digits at figure size, so it
 * needs the two apart; everywhere else wants them together, which is
 * {@link money}.
 */
function amount(value: number): string {
  return value >= 1000
    ? Math.round(value).toLocaleString("en-GH")
    : value.toFixed(2);
}

function money(value: number): string {
  return `${CURRENCY} ${amount(value)}`;
}

/**
 * A month-on-month change, in whichever unit stays readable.
 *
 * Percentages are the right unit for a normal month and a terrible one for the
 * second month of trading, where "▲ 668.2%" is arithmetically true and reads
 * like a glitch. Past a tripling the multiple is the plainer sentence.
 */
function formatChange(change: number): string {
  const size = Math.abs(change);
  if (size >= 200) return `${(size / 100 + 1).toFixed(1)}×`;
  return `${size.toFixed(1)}%`;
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
  onOpenOrder,
  onAuthError,
}: {
  token: string;
  storeName: string;
  /** Already polled above the tabs — no second request for the same rows. */
  orders: Order[];
  onSelectTab: (tab: "orders" | "catalog") => void;
  /** Opens the queue with one order scrolled to and focused. */
  onOpenOrder: (orderId: string) => void;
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
  const hasLowStock = stats.low_stock.length > 0;

  // Named only once it is worth naming. Every queue has an oldest order, and
  // saying "the oldest arrived just now" about a queue that is being kept up
  // with is noise dressed as an alarm.
  const oldestWaiting = (() => {
    if (waiting.length === 0) return null;
    const oldest = waiting.reduce((worst, order) =>
      order.created_at < worst.created_at ? order : worst,
    );
    const minutes = (Date.now() - new Date(oldest.created_at).getTime()) / 60_000;
    return minutes >= 20 ? formatRelative(oldest.created_at) : null;
  })();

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
    /* Two bands, and the gap between them is the argument: everything above the
       break is the shop *now* — who is waiting, what today took, what is about
       to run out — and everything below it is history. They used to be one flat
       column at a single gap, which made a twelve-month chart look exactly as
       urgent as five orders a rider is waiting on. */
    <div className="flex flex-col gap-10">
      <div className="flex flex-col gap-6">
        <header>
          <h2 className="text-heading text-ink">{greeting()}</h2>
          <p className="mt-1 text-body text-secondary">
            {stats.orders.total === 0
              ? `${storeName} hasn't taken an order yet. Everything here fills in once it does.`
              : `Here's how ${storeName} is doing.`}
          </p>
        </header>

        <section className="flex flex-col gap-4">
          {/* The band's name, for a reader who gets the outline rather than the
              gap. On screen the break between the two bands is the whole
              signal, and a heading over the first one would be chrome. */}
          <h3 className="sr-only">Right now</h3>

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
              {/* The count is on the tab badge and the list is right below, so
                  a third copy of "five" earns nothing. What neither of those
                  says is how long the worst one has been sitting. */}
              {oldestWaiting && ` The oldest arrived ${oldestWaiting}.`}
            </Notice>
          )}

          <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
            <StatTile
              label="Today"
              unit={CURRENCY}
              value={amount(stats.revenue.today)}
              hint={`${stats.orders.today} order${stats.orders.today === 1 ? "" : "s"}`}
              icon="wallet"
            />
            <StatTile
              label="This month"
              unit={CURRENCY}
              value={amount(stats.revenue.month)}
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
              // "On sale" is what a shopper reads as *discounted*. This is the
              // count of things in the catalog, and "Items" is what the Catalog
              // tab calls them.
              label="Items"
              value={String(stats.catalog.items)}
              // Hidden first: a hidden item is something the seller may want to
              // do something about, and an option count is trivia. Showing the
              // trivia whenever it existed meant a store with options never
              // learned it had an item customers can't see.
              hint={
                stats.catalog.hidden > 0
                  ? `${stats.catalog.hidden} hidden from customers`
                  : stats.catalog.variants > 0
                    ? `${stats.catalog.variants} option${stats.catalog.variants === 1 ? "" : "s"}`
                    : undefined
              }
              icon="grid"
            />
          </div>

          {/* The queue and the shelf, side by side on a wide screen. Full width,
              these two were a name at the left edge and a figure 800px away at
              the right; beside each other they read as one answer to "what
              needs me". `items-start` so the shorter card is short rather than
              padded out to match its neighbour. */}
          <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-4 lg:grid-cols-3">
            <Panel
              className={hasLowStock ? "lg:col-span-2" : "lg:col-span-3"}
              title="Latest orders"
              aside={
                <QuietButton onClick={() => onSelectTab("orders")}>
                  See all
                </QuietButton>
              }
            >
              {orders.length === 0 ? (
                <p className="py-6 text-center text-small text-muted">
                  Nothing yet. Orders land here the moment a customer places one.
                </p>
              ) : (
                <ul className="flex flex-col divide-y divide-divider">
                  {orders.slice(0, 5).map((order) => (
                    <li key={order.id} className="py-1 first:pt-0 last:pb-0">
                      {/* The whole row opens the order. A list of the five
                          things that need working, where working any of them
                          means starting again from the tab bar, is a list you
                          read rather than a list you use. */}
                      <button
                        type="button"
                        onClick={() => onOpenOrder(order.id)}
                        className="-mx-2 flex w-[calc(100%+1rem)] flex-wrap items-center justify-between gap-x-4 gap-y-1.5 rounded-field px-2 py-2.5 text-left transition-colors duration-150 hover:bg-soft focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-signal"
                      >
                        <span className="flex min-w-0 flex-col gap-1">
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
                          {/* How long it has been sitting there. Five rows all
                              wearing the same green chip say "five things are
                              live"; only the clock says which one is late. */}
                          <time
                            dateTime={order.created_at}
                            title={formatClock(order.created_at)}
                            className="text-micro text-muted"
                          >
                            {formatRelative(order.created_at)}
                          </time>
                        </span>
                        <span
                          title="What the shop earns on this order — the delivery fare isn't included"
                          className="flex-none text-small font-bold tabular-nums text-ink"
                        >
                          {money(order.item_subtotal)}
                        </span>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </Panel>

            {hasLowStock && (
              <Panel
                title="Running out"
                // "Threshold" is a word from the database, not from a shop.
                note="At or under the level you set"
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
                          <span className="font-medium text-muted">
                            {" "}
                            · {row.option}
                          </span>
                        )}
                      </span>
                      {/* The count is written out, not just coloured: red alone
                          is not something every reader can act on. */}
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
          </div>
        </section>
      </div>

      <section className="flex flex-col gap-4">
        {/* The break. Below this line nothing needs doing — it is the shop's
            record, and it is here to be read, not worked. */}
        <h3 className="text-body text-ink">Over time</h3>

        {/* `minmax(0,1fr)` rather than a bare `grid`: a single implicit column
            is an `auto` track, which lets a grid item's automatic minimum size
            push the track wider than the screen. A long item name in Best
            sellers did exactly that — 557px of page inside a 390px phone. */}
        <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-4 lg:grid-cols-3">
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
            {/* A real sentence, so it gets body-adjacent size and a measure: at
                13px across a desktop panel it ran to ~98 characters a line. */}
            <p className="measure mt-3 text-small text-secondary">
              What the shop itself earned — the delivery fare on each order is
              the rider&rsquo;s and ours, so it isn&rsquo;t counted here.
            </p>
          </Panel>

          {/* "Order mix" needed a glossary. This one says what the rows are. */}
          <Panel title="Orders by status" note="All time">
            <BarList rows={mix} empty="No orders yet." />
          </Panel>
        </div>

        <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-4 lg:grid-cols-3">
          {/* "Orders per day", not "Orders": two panels in one band both
              called Orders is a page that makes you read the small print to
              tell them apart. */}
          <Panel className="lg:col-span-2" title="Orders per day" note="Last 14 days">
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
      </section>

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
      // `min-w-0` belongs on the panel itself, not on each caller: whatever
      // container it lands in, a panel is allowed to be narrower than the
      // longest item name inside it. Its rows already truncate.
      className={`min-w-0 rounded-card border border-border bg-surface p-5 ${className}`}
    >
      <div className="mb-4 flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        {/* h4, not h3: a panel sits inside one of the page's two bands, and the
            band's own heading is the h3 above it. */}
        <h4 className="text-small font-extrabold text-ink">
          {title}
          {note && (
            <span className="ml-2 font-semibold text-muted">{note}</span>
          )}
        </h4>
        {aside}
      </div>
      {children}
    </section>
  );
}

function StatTile({
  label,
  value,
  unit,
  hint,
  change,
  icon,
}: {
  label: string;
  value: string;
  /** A currency symbol, set at label size beside the figure. */
  unit?: string;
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
        {/* Capitals sit too close at their default spacing; a short all-caps
            label wants 5–12% of it back. */}
        <span className="text-micro font-bold uppercase tracking-[0.06em] text-muted">
          {label}
        </span>
        <Icon name={icon} size={16} strokeWidth={2} className="flex-none text-slate" />
      </div>
      {/* No `truncate` on money. A tile too narrow for a six-figure month used
          to render "GH₵ 1,23…", which is not a smaller number — it is a wrong
          one. It wraps at the space instead.
          The symbol rides at label size: on a 360px phone the four characters
          of "GH₵ " were a third of the tile, and the digits are the figure. */}
      <p className="mt-2 text-title font-extrabold tabular-nums text-ink">
        {unit && (
          <>
            <span className="text-small font-bold text-muted">{unit}</span>
            {/* A real space, not a margin: it sets at the figure's size, and it
                is the only place the line may break — without it a narrow tile
                pushes "4,786" out through its own padding, and a reader hears
                "GH₵4,786" as one word. */}{" "}
          </>
        )}
        {value}
      </p>
      {typeof change === "number" ? (
        <p
          // The comparison is against the same *days* of last month, not the
          // whole of it — which is the honest way to compare the 3rd against a
          // finished month, and too long to print in a tile.
          title="Compared with the same days of last month"
          className={`mt-1 text-micro font-bold tabular-nums ${
            rising ? "text-tint-ink" : "text-[#a3211e]"
          }`}
        >
          {/* Direction is written as a sign as well as a colour, and the
              comparison is named — "up 12%" against what is the whole point. */}
          {rising ? "▲" : "▼"} {formatChange(change)} vs last month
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
    // The same two bands, at the same gaps, so the real page lands on top of
    // its own outline rather than beside it.
    <div className="flex flex-col gap-10" aria-hidden="true">
      <div className="flex flex-col gap-6">
        {/* Measured against the real thing rather than eyeballed: a greeting
            and its line, a tile that now holds a 28px figure, the queue panel
            at five rows. A skeleton whose blocks are the wrong height jumps at
            the end of the load it exists to steady. */}
        <div>
          <div className="h-6 w-36 rounded-full bg-soft" />
          <div className="mt-1.5 h-5 w-72 max-w-full rounded-full bg-soft" />
        </div>
        <div className="flex flex-col gap-4">
          <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
            {[0, 1, 2, 3].map((key) => (
              // Taller below `lg`: the change line ("▲ 12.4% vs last month")
              // takes two lines in a half-width tile and one in a
              // quarter-width one.
              <div
                key={key}
                className="h-[134px] rounded-card border border-border lg:h-[115px]"
              />
            ))}
          </div>
          <div className="grid grid-cols-[minmax(0,1fr)] gap-4 lg:grid-cols-3">
            <div className="h-[21rem] rounded-card border border-border lg:col-span-2" />
            <div className="hidden h-[17rem] rounded-card border border-border lg:block" />
          </div>
        </div>
      </div>
      <div className="flex flex-col gap-4">
        <div className="h-6 w-24 rounded-full bg-soft" />
        <div className="grid grid-cols-[minmax(0,1fr)] gap-4 lg:grid-cols-3">
          <div className="h-[24rem] rounded-card border border-border lg:col-span-2" />
          <div className="h-[24rem] rounded-card border border-border" />
        </div>
      </div>
      <p className="sr-only" role="status">
        Loading your figures…
      </p>
    </div>
  );
}
