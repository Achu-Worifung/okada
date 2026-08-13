"use client";

import { useCallback, useEffect, useState } from "react";
import { Button, Field, Notice, StatusChip } from "@/components/developers/ui";
import {
  ConfirmAction,
  EmptyState,
  Pager,
  RefreshButton,
  SearchInput,
  money,
  relativeTime,
} from "@/components/admin/ui";
import {
  ApiError,
  adminApi,
  type AdminSellerDetail,
  type AdminSellerPage,
  type AdminSellerRow,
} from "@/lib/admin-api";

const PAGE = 20;

/**
 * The seller roster: every store owner on the platform. Search by email or store
 * name, change a seller's email, and suspend a seller (locks the dashboard) or
 * just their store (pulls it from the shop) — the two moderation levers the
 * marketplace needs, mirroring the customer/driver rosters.
 */
export function SellersPanel({
  adminKey,
  onAuthError,
}: {
  adminKey: string;
  onAuthError: () => void;
}) {
  const [query, setQuery] = useState("");
  const [debounced, setDebounced] = useState("");
  const [offset, setOffset] = useState(0);
  const [page, setPage] = useState<AdminSellerPage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [expanded, setExpanded] = useState<string | null>(null);

  useEffect(() => {
    const id = window.setTimeout(() => setDebounced(query.trim()), 250);
    return () => window.clearTimeout(id);
  }, [query]);

  const load = useCallback(async () => {
    setBusy(true);
    setError(null);
    try {
      setPage(
        await adminApi.sellers(adminKey, {
          query: debounced || undefined,
          limit: PAGE,
          offset,
        }),
      );
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 403) onAuthError();
      else setError(caught instanceof ApiError ? caught.message : "Couldn't load sellers.");
    } finally {
      setBusy(false);
    }
  }, [adminKey, debounced, offset, onAuthError]);

  useEffect(() => {
    load();
  }, [load]);

  const patchRow = useCallback((row: AdminSellerRow) => {
    setPage((prev) =>
      prev
        ? { ...prev, items: prev.items.map((r) => (r.id === row.id ? row : r)) }
        : prev,
    );
  }, []);

  return (
    <div>
      <div className="flex flex-wrap items-center gap-3">
        <SearchInput
          value={query}
          onChange={(v) => {
            setQuery(v);
            setOffset(0);
          }}
          placeholder="Search email or store name"
        />
        <RefreshButton busy={busy} onRefresh={load} />
      </div>

      {error && (
        <div className="mt-5">
          <Notice tone="error">{error}</Notice>
        </div>
      )}

      {page && page.items.length === 0 ? (
        <div className="mt-6">
          <EmptyState
            icon="grid"
            title="No sellers"
            body="No store owners match your search yet."
          />
        </div>
      ) : (
        <ul className="mt-5 flex flex-col gap-3">
          {page?.items.map((row) => (
            <SellerRow
              key={row.id}
              adminKey={adminKey}
              row={row}
              expanded={expanded === row.id}
              onToggle={() =>
                setExpanded((cur) => (cur === row.id ? null : row.id))
              }
              onChanged={patchRow}
              onAuthError={onAuthError}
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

function SellerRow({
  adminKey,
  row,
  expanded,
  onToggle,
  onChanged,
  onAuthError,
}: {
  adminKey: string;
  row: AdminSellerRow;
  expanded: boolean;
  onToggle: () => void;
  onChanged: (row: AdminSellerRow) => void;
  onAuthError: () => void;
}) {
  const [detail, setDetail] = useState<AdminSellerDetail | null>(null);
  const [armed, setArmed] = useState<string | null>(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [editingEmail, setEditingEmail] = useState(false);
  const [email, setEmail] = useState(row.email);

  useEffect(() => {
    if (!expanded || detail) return;
    adminApi
      .seller(adminKey, row.id)
      .then(setDetail)
      .catch((caught) => {
        if (caught instanceof ApiError && caught.status === 403) onAuthError();
      });
  }, [expanded, detail, adminKey, row.id, onAuthError]);

  async function run(action: () => Promise<AdminSellerRow>) {
    setRunning(true);
    setError(null);
    try {
      onChanged(await action());
      setArmed(null);
      setEditingEmail(false);
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 403) onAuthError();
      else setError(caught instanceof ApiError ? caught.message : "Action failed.");
    } finally {
      setRunning(false);
    }
  }

  return (
    <li className="rounded-card border border-border bg-surface p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <button
          type="button"
          onClick={onToggle}
          className="min-w-0 text-left"
        >
          <span className="flex flex-wrap items-center gap-2">
            <span className="text-body font-bold text-ink">
              {row.store_name ?? "(no store)"}
            </span>
            {row.is_suspended && <StatusChip tone="revoked">Seller suspended</StatusChip>}
            {row.store_suspended && <StatusChip tone="revoked">Store pulled</StatusChip>}
            {!row.is_suspended && !row.store_suspended && (
              <StatusChip tone={row.is_open ? "live" : "neutral"}>
                {row.is_open ? "Open" : "Closed"}
              </StatusChip>
            )}
          </span>
          <span className="mt-1 block text-small text-secondary">
            {row.email}
            {row.phone ? ` · ${row.phone}` : ""}
            {row.rating_count > 0
              ? ` · ★ ${row.rating_avg.toFixed(1)} (${row.rating_count})`
              : ""}
          </span>
        </button>
      </div>

      {expanded && (
        <div className="mt-4 border-t border-divider pt-4">
          {error && (
            <div className="mb-3">
              <Notice tone="error">{error}</Notice>
            </div>
          )}

          {editingEmail ? (
            <div className="mb-4 flex flex-wrap items-end gap-2">
              <div className="flex-1 min-w-[16rem]">
                <Field label="Seller email" value={email} onChange={setEmail} />
              </div>
              <Button
                type="button"
                busy={running}
                onClick={() => run(() => adminApi.changeSellerEmail(adminKey, row.id, email))}
              >
                Save
              </Button>
              <button
                type="button"
                onClick={() => {
                  setEditingEmail(false);
                  setEmail(row.email);
                }}
                className="px-3 py-3 text-small font-bold text-secondary hover:text-ink"
              >
                Cancel
              </button>
            </div>
          ) : (
            <div className="mb-4">
              <Button type="button" variant="secondary" onClick={() => setEditingEmail(true)}>
                Change email
              </Button>
            </div>
          )}

          {detail && (
            <p className="mb-4 text-small text-secondary">
              {detail.item_count} item{detail.item_count === 1 ? "" : "s"} ·{" "}
              {detail.recent_orders.length} recent order
              {detail.recent_orders.length === 1 ? "" : "s"}
              {detail.recent_orders[0]
                ? ` · last ${money(detail.recent_orders[0].total)} ${relativeTime(
                    detail.recent_orders[0].created_at,
                  )}`
                : ""}
            </p>
          )}

          <div className="flex flex-wrap gap-2">
            <ConfirmAction
              label={row.store_suspended ? "Restore store" : "Pull store"}
              confirmLabel={row.store_suspended ? "Restore store" : "Pull store"}
              consequence={
                row.store_suspended
                  ? "The store will appear to customers again."
                  : "The store disappears from the shop and stops taking orders."
              }
              tone={row.store_suspended ? "primary" : "danger"}
              busy={running}
              disabled={row.store_id === null}
              armed={armed === "store"}
              onArmedChange={(a) => setArmed(a ? "store" : null)}
              onConfirm={() =>
                run(() =>
                  row.store_suspended
                    ? adminApi.unsuspendStore(adminKey, row.id)
                    : adminApi.suspendStore(adminKey, row.id),
                )
              }
            />
            <ConfirmAction
              label={row.is_suspended ? "Unsuspend seller" : "Suspend seller"}
              confirmLabel={row.is_suspended ? "Unsuspend seller" : "Suspend seller"}
              consequence={
                row.is_suspended
                  ? "The seller can sign in and manage their store again."
                  : "The seller is signed out and blocked from the dashboard."
              }
              tone={row.is_suspended ? "primary" : "danger"}
              busy={running}
              armed={armed === "seller"}
              onArmedChange={(a) => setArmed(a ? "seller" : null)}
              onConfirm={() =>
                run(() =>
                  row.is_suspended
                    ? adminApi.unsuspendSeller(adminKey, row.id)
                    : adminApi.suspendSeller(adminKey, row.id),
                )
              }
            />
          </div>
        </div>
      )}
    </li>
  );
}
