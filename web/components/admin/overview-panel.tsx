"use client";

import { StatCard, money } from "@/components/admin/ui";
import type {
  AdminOverview,
  DeliveryStatus,
  PlatformSettings,
} from "@/lib/admin-api";

/**
 * The landing view: headline counters plus a proportional breakdown of every
 * order by its current lifecycle state.
 */
export function OverviewPanel({
  data,
  settings,
}: {
  data: AdminOverview;
  settings: PlatformSettings | null;
}) {
  return (
    <div>
      <section aria-label="Key metrics">
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
          <StatCard
            icon="signal"
            label="Active now"
            value={data.active_deliveries}
            sub="On the way or in transit"
            tone="signal"
          />
          <StatCard
            icon="clock"
            label="Finding a rider"
            value={data.pending_deliveries}
            sub="Awaiting a match"
            tone={data.pending_deliveries > 0 ? "warn" : "neutral"}
          />
          <StatCard
            icon="bike"
            label="Riders online"
            value={data.online_riders}
            sub={`${data.total_riders} total drivers`}
          />
          <StatCard
            icon="shield"
            label="To verify"
            value={data.pending_verifications}
            sub={
              data.action_needed_drivers > 0
                ? `${data.action_needed_drivers} need action`
                : "Driver documents"
            }
            tone={data.pending_verifications > 0 ? "warn" : "neutral"}
          />
        </div>

        <div className="mt-4 grid grid-cols-2 gap-4 lg:grid-cols-4">
          <StatCard
            icon="package"
            label="Orders today"
            value={data.deliveries_today}
            sub={`${data.total_deliveries} all-time`}
          />
          <StatCard
            icon="wallet"
            label="Revenue today"
            value={money(data.revenue_today)}
            sub="Delivered orders"
            tone="signal"
          />
          <StatCard
            icon="receipt"
            label="Revenue all-time"
            value={money(data.revenue_total)}
            sub={`${data.delivered_deliveries} delivered`}
          />
          <StatCard
            icon="star"
            label="Average fare"
            value={money(data.average_fare)}
            sub="Per delivered order"
          />
        </div>

        {/* Who's on the platform, as opposed to what's moving on it. Growth and
            suspensions are the two numbers an operator checks without having to
            open the roster. */}
        <div className="mt-4 grid grid-cols-2 gap-4 lg:grid-cols-4">
          <StatCard
            icon="users"
            label="Customers"
            value={data.total_senders}
            sub={`${data.total_users} accounts in all`}
          />
          <StatCard
            icon="bike"
            label="Drivers"
            value={data.total_riders}
            sub={`${data.online_riders} online now`}
          />
          <StatCard
            icon="plus"
            label="Joined today"
            value={data.new_users_today}
            sub="New accounts, both sides"
            tone={data.new_users_today > 0 ? "signal" : "neutral"}
          />
          <StatCard
            icon="alert"
            label="Suspended"
            value={data.banned_users}
            sub="Locked out of the app"
            tone={data.banned_users > 0 ? "warn" : "neutral"}
          />
        </div>

        {/* Open disputes is an operational queue that shouldn't need a tab
            switch to notice; the launch incentive is a standing cost while it's
            on — both belong on the landing view. */}
        <div className="mt-4 grid grid-cols-2 gap-4 lg:grid-cols-4">
          <StatCard
            icon="alert"
            label="Open disputes"
            value={data.open_disputes}
            sub="Awaiting review"
            tone={data.open_disputes > 0 ? "warn" : "neutral"}
          />
          {settings && (
            <StatCard
              icon="clock"
              label="Hourly pay"
              value={settings.hourly_pay_enabled ? "On" : "Off"}
              sub={
                settings.hourly_pay_enabled
                  ? `${money(settings.hourly_rate)} per rider hour`
                  : "Riders earn per delivery only"
              }
              tone={settings.hourly_pay_enabled ? "signal" : "neutral"}
            />
          )}
        </div>
      </section>

      <section className="mt-10" aria-label="Orders by status">
        <h2 className="text-heading text-ink">Orders by status</h2>
        <p className="mt-1 text-small text-secondary">
          Every order on the platform, by the state it&rsquo;s in right now.
        </p>
        <StatusBreakdown breakdown={data.status_breakdown} total={data.total_deliveries} />
      </section>
    </div>
  );
}

const ORDER: { status: DeliveryStatus; label: string; bar: string }[] = [
  { status: "pending", label: "Finding a rider", bar: "bg-[#c8871b]" },
  { status: "accepted", label: "Accepted", bar: "bg-signal" },
  { status: "picked_up", label: "Picked up", bar: "bg-[#00a15b]" },
  { status: "in_transit", label: "In transit", bar: "bg-signal-bright" },
  { status: "delivered", label: "Delivered", bar: "bg-slate" },
  { status: "cancelled", label: "Cancelled", bar: "bg-[#c0605d]" },
  { status: "expired", label: "Expired", bar: "bg-[#d8b4b3]" },
];

function StatusBreakdown({
  breakdown,
  total,
}: {
  breakdown: Record<string, number>;
  total: number;
}) {
  if (total === 0) {
    return (
      <div className="mt-5 rounded-card border border-dashed border-border px-6 py-10 text-center text-small text-secondary">
        No orders booked yet.
      </div>
    );
  }
  return (
    <div className="mt-5 rounded-card border border-border bg-surface p-5">
      {/* Proportional stacked bar */}
      <div className="flex h-3 w-full overflow-hidden rounded-full bg-soft">
        {ORDER.map(({ status, bar }) => {
          const count = breakdown[status] ?? 0;
          if (count === 0) return null;
          return (
            <span
              key={status}
              className={bar}
              style={{ width: `${(count / total) * 100}%` }}
              aria-hidden="true"
            />
          );
        })}
      </div>
      <ul className="mt-5 grid grid-cols-2 gap-x-6 gap-y-3 sm:grid-cols-3 lg:grid-cols-4">
        {ORDER.map(({ status, label, bar }) => {
          const count = breakdown[status] ?? 0;
          const pct = total > 0 ? Math.round((count / total) * 100) : 0;
          return (
            <li key={status} className="flex items-center gap-2.5">
              <span className={`h-2.5 w-2.5 flex-none rounded-full ${bar}`} aria-hidden="true" />
              <span className="min-w-0 flex-1 truncate text-small text-secondary">
                {label}
              </span>
              <span className="text-small font-bold text-ink">{count}</span>
              <span className="w-9 text-right text-micro text-muted">{pct}%</span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
