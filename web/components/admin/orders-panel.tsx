"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Notice } from "@/components/developers/ui";
import {
  DeliveryStatusPill,
  EmptyState,
  FilterChips,
  Pager,
  RefreshBar,
  SearchInput,
  TrackingPanel,
  TrackingRefChip,
  money,
  relativeTime,
} from "@/components/admin/ui";
import { Icon } from "@/components/icons";
import {
  ApiError,
  adminApi,
  type AdminDelivery,
  type AdminDeliveryDetail,
  type AdminDeliveryPage,
} from "@/lib/admin-api";

const PAGE = 20;
const POLL_MS = 8000;

const STATUS_FILTERS = [
  { id: "", label: "All" },
  { id: "pending", label: "Finding rider" },
  { id: "accepted", label: "Accepted" },
  { id: "picked_up", label: "Picked up" },
  { id: "in_transit", label: "In transit" },
  { id: "delivered", label: "Delivered" },
  { id: "cancelled", label: "Cancelled" },
  { id: "expired", label: "Expired" },
] as const;

/**
 * The live-orders board: every delivery on the platform, filterable by state
 * and searchable across both parties, auto-refreshing on an 8-second poll while
 * "Live". A row expands to its fare breakdown and status timeline.
 */
export function OrdersPanel({
  adminKey,
  onAuthError,
}: {
  adminKey: string;
  onAuthError: () => void;
}) {
  const [status, setStatus] = useState<string>("");
  const [query, setQuery] = useState("");
  const [debounced, setDebounced] = useState("");
  const [offset, setOffset] = useState(0);
  const [live, setLive] = useState(true);

  const [page, setPage] = useState<AdminDeliveryPage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [updatedAt, setUpdatedAt] = useState<Date | null>(null);
  const [expanded, setExpanded] = useState<string | null>(null);

  // Debounce the search box so each keystroke doesn't hit the API.
  useEffect(() => {
    const t = window.setTimeout(() => {
      setDebounced(query);
      setOffset(0);
    }, 300);
    return () => window.clearTimeout(t);
  }, [query]);

  const load = useCallback(async () => {
    setBusy(true);
    try {
      const result = await adminApi.deliveries(adminKey, {
        status: status || undefined,
        q: debounced || undefined,
        limit: PAGE,
        offset,
      });
      setPage(result);
      setUpdatedAt(new Date());
      setError(null);
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 403) return onAuthError();
      setError(caught instanceof ApiError ? caught.message : "Could not load orders.");
    } finally {
      setBusy(false);
    }
  }, [adminKey, status, debounced, offset, onAuthError]);

  useEffect(() => {
    load();
  }, [load]);

  // Poll while live. A ref keeps the interval pinned to the latest `load`
  // without tearing the timer down on every dependency change.
  const loadRef = useRef(load);
  loadRef.current = load;
  useEffect(() => {
    if (!live) return;
    const id = window.setInterval(() => loadRef.current(), POLL_MS);
    return () => window.clearInterval(id);
  }, [live]);

  const items = page?.items ?? [];

  return (
    <div>
      <div className="flex flex-col gap-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <SearchInput
            value={query}
            onChange={setQuery}
            placeholder="Search address, recipient, sender or rider"
          />
          <RefreshBar
            live={live}
            onToggle={() => setLive((v) => !v)}
            onRefresh={load}
            updatedAt={updatedAt}
            busy={busy}
          />
        </div>
        <FilterChips
          options={[...STATUS_FILTERS]}
          active={status}
          onChange={(id) => {
            setStatus(id);
            setOffset(0);
          }}
        />
      </div>

      {error && (
        <div className="mt-5">
          <Notice tone="error">{error}</Notice>
        </div>
      )}

      {items.length === 0 && !busy ? (
        <div className="mt-6">
          <EmptyState
            icon="package"
            title="No orders match"
            body="Nothing here for this filter yet. Orders appear the moment a sender books, wherever they are."
          />
        </div>
      ) : (
        <ul className="mt-6 flex flex-col gap-3">
          {items.map((delivery) => (
            <OrderRow
              key={delivery.id}
              delivery={delivery}
              adminKey={adminKey}
              expanded={expanded === delivery.id}
              onToggle={() =>
                setExpanded((cur) => (cur === delivery.id ? null : delivery.id))
              }
            />
          ))}
        </ul>
      )}

      {page && (
        <Pager offset={offset} limit={PAGE} total={page.total} onOffset={setOffset} />
      )}
    </div>
  );
}

function OrderRow({
  delivery,
  adminKey,
  expanded,
  onToggle,
}: {
  delivery: AdminDelivery;
  adminKey: string;
  expanded: boolean;
  onToggle: () => void;
}) {
  return (
    <li className="overflow-hidden rounded-card border border-border bg-surface">
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={expanded}
        className="flex w-full items-center gap-4 p-4 text-left transition-colors duration-150 hover:bg-soft"
      >
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <DeliveryStatusPill status={delivery.status} />
            {/* Plain text, not a control: this row header is itself a <button>,
                so anything clickable in here would be nested interactive
                content. The copy/open actions live in the expanded panel. */}
            <TrackingRefChip deliveryId={delivery.id} />
            {delivery.stop_count > 0 && (
              <span className="rounded-full bg-soft px-2 py-0.5 text-micro font-bold text-slate">
                +{delivery.stop_count} stops
              </span>
            )}
            <span className="text-micro text-muted">{relativeTime(delivery.created_at)}</span>
          </div>
          <p className="mt-2 truncate text-body font-semibold text-ink">
            {delivery.pickup_address} <span className="text-muted">→</span>{" "}
            {delivery.dropoff_address}
          </p>
          <p className="mt-1 truncate text-micro text-secondary">
            {delivery.sender_name ?? "Unknown sender"}
            {" → "}
            {delivery.recipient_name}
            {" · "}
            {delivery.rider_name ? `Rider: ${delivery.rider_name}` : "No rider yet"}
          </p>
        </div>
        <div className="flex flex-none flex-col items-end gap-1">
          <span className="text-body font-bold text-ink">{money(delivery.total_fare)}</span>
          <PaymentBadge method={delivery.payment_method} status={delivery.payment_status} />
        </div>
        <Icon
          name="chevronDown"
          size={18}
          strokeWidth={2}
          className={`flex-none text-muted transition-transform duration-200 ${expanded ? "rotate-180" : ""}`}
        />
      </button>

      {expanded && <OrderDetail id={delivery.id} adminKey={adminKey} />}
    </li>
  );
}

function PaymentBadge({ method, status }: { method: string; status: string }) {
  const paid = status === "paid";
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[0.6875rem] font-bold ${
        paid ? "bg-tint text-tint-ink" : "bg-soft text-slate"
      }`}
    >
      {method === "cash" ? "Cash" : "Mobile Money"} · {status}
    </span>
  );
}

function OrderDetail({ id, adminKey }: { id: string; adminKey: string }) {
  const [detail, setDetail] = useState<AdminDeliveryDetail | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    adminApi
      .delivery(adminKey, id)
      .then((d) => !cancelled && setDetail(d))
      .catch((caught) => {
        if (!cancelled)
          setError(caught instanceof ApiError ? caught.message : "Could not load detail.");
      });
    return () => {
      cancelled = true;
    };
  }, [id, adminKey]);

  if (error) {
    return (
      <div className="border-t border-divider p-4">
        <Notice tone="error">{error}</Notice>
      </div>
    );
  }
  if (!detail) {
    return (
      <p className="border-t border-divider p-4 text-small text-muted" role="status">
        Loading…
      </p>
    );
  }

  return (
    <div className="grid gap-6 border-t border-divider bg-soft/40 p-4 sm:grid-cols-2 sm:p-5">
      <div>
        <h3 className="text-micro font-bold uppercase tracking-[0.06em] text-muted">
          Fare breakdown
        </h3>
        <dl className="mt-3 flex flex-col gap-1.5 text-small">
          <Line label="Base fare" value={money(detail.base_fare)} />
          <Line label={`Distance (${detail.distance_km.toFixed(1)} km)`} value={money(detail.distance_fee)} />
          <Line label="Service fee" value={money(detail.service_fee)} />
          <div className="mt-1 border-t border-divider pt-2">
            <Line label="Total" value={money(detail.total_fare)} strong />
          </div>
        </dl>

        <h3 className="mt-5 text-micro font-bold uppercase tracking-[0.06em] text-muted">
          Contacts
        </h3>
        <dl className="mt-3 flex flex-col gap-1.5 text-small">
          <Line label="Sender" value={detail.sender_phone ?? "—"} />
          <Line label="Recipient" value={detail.recipient_phone} />
          {detail.rider_phone && <Line label="Rider" value={detail.rider_phone} />}
        </dl>
        {detail.package_description && (
          <p className="mt-4 rounded-field bg-surface p-3 text-small text-secondary">
            <span className="font-bold text-ink">Package:</span>{" "}
            {detail.package_description}
          </p>
        )}
      </div>

      <div>
        <TrackingPanel deliveryId={id} />

        <h3 className="mt-6 text-micro font-bold uppercase tracking-[0.06em] text-muted">
          Timeline
        </h3>
        {detail.events.length === 0 ? (
          <p className="mt-3 text-small text-muted">No events yet.</p>
        ) : (
          <ol className="mt-3 flex flex-col gap-0">
            {detail.events.map((event, i) => (
              <li key={i} className="flex gap-3">
                <div className="flex flex-col items-center">
                  <span className="mt-1 h-2.5 w-2.5 flex-none rounded-full bg-signal" aria-hidden="true" />
                  {i < detail.events.length - 1 && (
                    <span className="w-px flex-1 bg-border" aria-hidden="true" />
                  )}
                </div>
                <div className="pb-4">
                  <p className="text-small font-bold text-ink">
                    {event.status.replace(/_/g, " ")}
                  </p>
                  <p className="text-micro text-muted">
                    {new Date(event.created_at).toLocaleString(undefined, {
                      day: "numeric",
                      month: "short",
                      hour: "2-digit",
                      minute: "2-digit",
                    })}
                  </p>
                  {event.note && (
                    <p className="mt-0.5 text-micro text-secondary">{event.note}</p>
                  )}
                </div>
              </li>
            ))}
          </ol>
        )}
      </div>
    </div>
  );
}

function Line({
  label,
  value,
  strong,
}: {
  label: string;
  value: string;
  strong?: boolean;
}) {
  return (
    <div className="flex items-center justify-between gap-4">
      <dt className={strong ? "font-bold text-ink" : "text-secondary"}>{label}</dt>
      <dd className={strong ? "font-extrabold text-ink" : "font-semibold text-ink"}>
        {value}
      </dd>
    </div>
  );
}
