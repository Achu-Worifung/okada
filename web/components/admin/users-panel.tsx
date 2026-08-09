"use client";

import { useCallback, useEffect, useState } from "react";
import { Button, Notice } from "@/components/developers/ui";
import {
  ConfirmAction,
  DeliveryStatusPill,
  EmptyState,
  FilterChips,
  Pager,
  RefreshButton,
  SearchInput,
  money,
  relativeTime,
} from "@/components/admin/ui";
import { Icon } from "@/components/icons";
import {
  ApiError,
  adminApi,
  type AdminModerationEvent,
  type AdminUser,
  type AdminUserDetail,
  type AdminUserPage,
} from "@/lib/admin-api";

const PAGE = 20;

/** Server-side, unlike the driver roster's chips — so the pager stays honest. */
const STATE_FILTERS: { id: BannedFilter; label: string }[] = [
  { id: "", label: "All customers" },
  { id: "active", label: "Active" },
  { id: "banned", label: "Suspended" },
];

type BannedFilter = "" | "active" | "banned";

function bannedParam(filter: BannedFilter): boolean | undefined {
  if (filter === "banned") return true;
  if (filter === "active") return false;
  return undefined;
}

/**
 * The customer roster: search and page every sender on the platform, filter to
 * suspended accounts, and open one up to see what they've ordered, what's
 * attached to the account, and their moderation history.
 *
 * Where the driver roster judges an account on documents, this one judges it on
 * behaviour — order counts, spend and how often they cancel — because that's
 * what an operator has to go on when a rider reports a customer.
 */
export function UsersPanel({
  adminKey,
  onAuthError,
  onModerated,
}: {
  adminKey: string;
  onAuthError: () => void;
  onModerated: () => void;
}) {
  const [query, setQuery] = useState("");
  const [debounced, setDebounced] = useState("");
  const [state, setState] = useState<BannedFilter>("");
  const [offset, setOffset] = useState(0);

  const [page, setPage] = useState<AdminUserPage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [expanded, setExpanded] = useState<string | null>(null);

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
      const result = await adminApi.users(adminKey, {
        q: debounced || undefined,
        banned: bannedParam(state),
        limit: PAGE,
        offset,
      });
      setPage(result);
      setError(null);
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 403) return onAuthError();
      setError(caught instanceof ApiError ? caught.message : "Could not load customers.");
    } finally {
      setBusy(false);
    }
  }, [adminKey, debounced, state, offset, onAuthError]);

  useEffect(() => {
    load();
  }, [load]);

  /** Replace one row in place after a ban, without a full reload flash. */
  const patchUser = useCallback(
    (updated: AdminUser) => {
      setPage((cur) =>
        cur
          ? {
              ...cur,
              items: cur.items.map((u) =>
                u.user_id === updated.user_id ? { ...u, ...updated } : u,
              ),
            }
          : cur,
      );
      onModerated();
    },
    [onModerated],
  );

  const items = page?.items ?? [];

  return (
    <div>
      <div className="flex flex-col gap-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <SearchInput
            value={query}
            onChange={setQuery}
            placeholder="Search by name or phone"
          />
          <RefreshButton onRefresh={load} busy={busy} label="Refresh customers" />
        </div>
        <FilterChips
          options={STATE_FILTERS}
          active={state}
          onChange={(id) => {
            setState(id);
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
            icon="users"
            title="No customers here"
            body="Nobody matches this view. Customers appear as soon as they sign in to the app for the first time."
          />
        </div>
      ) : (
        <ul className="mt-6 flex flex-col gap-3">
          {items.map((user) => (
            <UserRow
              key={user.user_id}
              user={user}
              adminKey={adminKey}
              expanded={expanded === user.user_id}
              onToggle={() =>
                setExpanded((cur) => (cur === user.user_id ? null : user.user_id))
              }
              onAuthError={onAuthError}
              onModerated={patchUser}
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

function UserRow({
  user,
  adminKey,
  expanded,
  onToggle,
  onAuthError,
  onModerated,
}: {
  user: AdminUser;
  adminKey: string;
  expanded: boolean;
  onToggle: () => void;
  onAuthError: () => void;
  onModerated: (updated: AdminUser) => void;
}) {
  const initial = user.avatar_initial ?? user.name?.trim().charAt(0).toUpperCase() ?? "?";

  return (
    <li className="overflow-hidden rounded-card border border-border bg-surface">
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={expanded}
        className="flex w-full items-center gap-4 p-4 text-left transition-colors duration-150 hover:bg-soft"
      >
        <span className="grid h-11 w-11 flex-none place-items-center rounded-full bg-tint text-body font-extrabold text-tint-ink">
          {initial}
        </span>
        <div className="min-w-0 flex-1">
          <p className="flex items-center gap-2 truncate text-body font-semibold text-ink">
            <span className="truncate">{user.name ?? "Unnamed customer"}</span>
            {user.is_banned && (
              <span className="flex-none rounded-full bg-[#fdf3f2] px-2 py-0.5 text-micro font-bold text-[#a3211e]">
                Suspended
              </span>
            )}
          </p>
          <p className="mt-0.5 truncate text-micro text-secondary">
            {user.phone}
            {" · joined "}
            {relativeTime(user.joined_at)}
            {user.last_order_at
              ? ` · last order ${relativeTime(user.last_order_at)}`
              : " · never ordered"}
          </p>
        </div>
        <div className="hidden flex-none text-right sm:block">
          <p className="text-small font-bold text-ink">{user.total_orders}</p>
          <p className="text-micro text-muted">orders</p>
        </div>
        <div className="hidden flex-none text-right md:block">
          <p className="text-small font-bold text-ink">{money(user.total_spend)}</p>
          <p className="text-micro text-muted">spent</p>
        </div>
        <Icon
          name="chevronDown"
          size={18}
          strokeWidth={2}
          className={`flex-none text-muted transition-transform duration-200 ${expanded ? "rotate-180" : ""}`}
        />
      </button>

      {expanded && (
        <UserDetail
          user={user}
          adminKey={adminKey}
          onAuthError={onAuthError}
          onModerated={onModerated}
        />
      )}
    </li>
  );
}

/**
 * Everything below the summary line. The list endpoint returns the summary only,
 * so the orders/account sections are fetched here, on first expand.
 */
function UserDetail({
  user,
  adminKey,
  onAuthError,
  onModerated,
}: {
  user: AdminUser;
  adminKey: string;
  onAuthError: () => void;
  onModerated: (updated: AdminUser) => void;
}) {
  const [detail, setDetail] = useState<AdminUserDetail | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setDetail(await adminApi.user(adminKey, user.user_id));
      setError(null);
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 403) return onAuthError();
      setError(
        caught instanceof ApiError ? caught.message : "Could not load this customer.",
      );
    }
  }, [adminKey, user.user_id, onAuthError]);

  useEffect(() => {
    load();
  }, [load]);

  /** Keep the roster row and the open detail in step after a ban. */
  const applyModeration = useCallback(
    (updated: AdminUserDetail) => {
      setDetail(updated);
      onModerated(updated);
    },
    [onModerated],
  );

  return (
    <>
      <UserStats user={detail ?? user} />
      {error ? (
        <div className="border-t border-divider bg-soft/40 p-4 sm:p-5">
          <Notice tone="error">{error}</Notice>
        </div>
      ) : (
        <>
          <UserOrders detail={detail} />
          <UserAccount detail={detail} />
        </>
      )}
      <UserModeration
        user={detail ?? user}
        adminKey={adminKey}
        onAuthError={onAuthError}
        onModerated={applyModeration}
      />
    </>
  );
}

function UserStats({ user }: { user: AdminUser }) {
  const percent = `${Math.round(user.cancellation_rate * 100)}%`;
  // A cancellation rate over a handful of orders is noise, so say what it's over
  // rather than letting "100%" off one cancelled order read as a verdict.
  const finished = user.completed_orders + user.cancelled_orders;

  return (
    <div className="border-t border-divider bg-soft/40 px-4 pt-4 sm:px-5 sm:pt-5">
      <h3 className="text-micro font-bold uppercase tracking-[0.06em] text-muted">
        Ordering
      </h3>
      <dl className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <StatCell
          label="Completed"
          value={String(user.completed_orders)}
          sub={`${user.total_orders} placed in total`}
        />
        <StatCell
          label="Cancelled"
          value={String(user.cancelled_orders)}
          sub={finished ? `${percent} of ${finished} finished` : "Nothing finished yet"}
        />
        <StatCell
          label="In flight"
          value={String(user.active_orders)}
          sub={user.active_orders ? "Being delivered now" : "Nothing out right now"}
        />
        <StatCell
          label="Spend"
          value={money(user.total_spend)}
          sub="Delivered orders only"
          strong
        />
      </dl>
      {(user.disputes_filed > 0 || !user.terms_accepted_version) && (
        <p className="mt-3 text-micro text-secondary">
          {user.disputes_filed > 0 &&
            `${user.disputes_filed} dispute${user.disputes_filed === 1 ? "" : "s"} filed.`}
          {user.disputes_filed > 0 && !user.terms_accepted_version && " "}
          {!user.terms_accepted_version && "Has not accepted the terms."}
        </p>
      )}
    </div>
  );
}

function UserOrders({ detail }: { detail: AdminUserDetail | null }) {
  return (
    <div className="border-t border-divider bg-soft/40 px-4 pt-4 sm:px-5 sm:pt-5">
      <h3 className="text-micro font-bold uppercase tracking-[0.06em] text-muted">
        Recent orders
      </h3>
      {detail === null ? (
        <p className="py-4 text-small text-muted" role="status">
          Loading orders…
        </p>
      ) : detail.recent_orders.length === 0 ? (
        <p className="py-4 text-small text-muted">
          This customer has never placed an order.
        </p>
      ) : (
        <ul className="mt-3 flex flex-col gap-2">
          {detail.recent_orders.map((order) => (
            <li
              key={order.id}
              className="flex flex-wrap items-center gap-x-3 gap-y-1.5 rounded-card border border-border bg-surface p-3"
            >
              <DeliveryStatusPill status={order.status} />
              <span className="min-w-0 flex-1 truncate text-small text-ink">
                {order.pickup_address} → {order.dropoff_address}
              </span>
              <span className="flex-none text-small font-bold text-ink">
                {money(order.total_fare)}
              </span>
              <span className="flex-none text-micro text-muted">
                {order.rider_name ?? "no rider yet"} · {relativeTime(order.created_at)}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function UserAccount({ detail }: { detail: AdminUserDetail | null }) {
  if (detail === null) return null;
  const { payment_methods: methods, devices } = detail;

  return (
    <div className="grid gap-4 border-t border-divider bg-soft/40 px-4 pt-4 sm:grid-cols-2 sm:px-5 sm:pt-5">
      <div>
        <h3 className="text-micro font-bold uppercase tracking-[0.06em] text-muted">
          Payment methods
        </h3>
        {methods.length === 0 ? (
          <p className="mt-3 text-small text-muted">No saved MoMo account.</p>
        ) : (
          <ul className="mt-3 flex flex-col gap-2">
            {methods.map((method) => (
              <li key={method.id} className="text-small text-ink">
                <span className="font-semibold uppercase">{method.provider}</span>{" "}
                <span className="font-mono text-secondary">{method.masked_phone}</span>
                {method.is_default && (
                  <span className="ml-2 rounded-full bg-tint px-2 py-0.5 text-micro font-bold text-tint-ink">
                    Default
                  </span>
                )}
                <span className="block text-micro text-muted">
                  {method.account_name}
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>
      <div>
        <h3 className="text-micro font-bold uppercase tracking-[0.06em] text-muted">
          Devices
        </h3>
        {devices.length === 0 ? (
          <p className="mt-3 text-small text-muted">
            No device registered — they get no push notifications.
          </p>
        ) : (
          <ul className="mt-3 flex flex-col gap-2">
            {devices.map((device) => (
              <li key={device.token_hint + device.created_at} className="text-small">
                <span className="capitalize text-ink">{device.platform}</span>{" "}
                <span className="font-mono text-micro text-muted">
                  {device.token_hint}
                </span>
                <span className="block text-micro text-muted">
                  registered {relativeTime(device.created_at)}
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

/**
 * Suspend / reinstate a customer. Unlike a rider ban there's no live state to
 * tear down, but it is still the sharpest lever here — it locks them out of the
 * app entirely — so it sits behind the same confirm.
 */
function UserModeration({
  user,
  adminKey,
  onAuthError,
  onModerated,
}: {
  user: AdminUser;
  adminKey: string;
  onAuthError: () => void;
  onModerated: (updated: AdminUserDetail) => void;
}) {
  const [reason, setReason] = useState("");
  const [armed, setArmed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [history, setHistory] = useState<AdminModerationEvent[] | null>(null);

  const loadHistory = useCallback(async () => {
    try {
      setHistory(await adminApi.userModeration(adminKey, user.user_id));
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 403) return onAuthError();
      // The history is a read-only extra; a failure shouldn't block moderating.
    }
  }, [adminKey, user.user_id, onAuthError]);

  // The section only mounts when the row is expanded, so fetch once then.
  useEffect(() => {
    loadHistory();
  }, [loadHistory]);

  async function run(action: "ban" | "unban") {
    setBusy(true);
    setError(null);
    try {
      const updated =
        action === "ban"
          ? await adminApi.banUser(adminKey, user.user_id, reason.trim() || null)
          : await adminApi.unbanUser(adminKey, user.user_id);
      setArmed(false);
      setReason("");
      onModerated(updated);
      await loadHistory();
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 403) return onAuthError();
      setError(
        caught instanceof ApiError ? caught.message : "Could not update the suspension.",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="border-t border-divider bg-soft/40 p-4 sm:p-5">
      <h3 className="text-micro font-bold uppercase tracking-[0.06em] text-muted">
        Moderation
      </h3>

      {user.is_banned ? (
        <div className="mt-3">
          <p className="rounded-field bg-[#fdf3f2] px-3 py-2.5 text-small font-semibold text-[#a3211e]">
            Suspended{user.banned_at ? ` ${relativeTime(user.banned_at)}` : ""}
            {user.ban_reason ? ` — ${user.ban_reason}` : ""}
          </p>
          {error && (
            <div className="mt-3">
              <Notice tone="error">{error}</Notice>
            </div>
          )}
          <div className="mt-3">
            <Button
              type="button"
              variant="secondary"
              busy={busy}
              onClick={() => run("unban")}
            >
              Reinstate
            </Button>
          </div>
        </div>
      ) : (
        <div className="mt-3">
          <label
            className="block text-small font-bold text-ink"
            htmlFor={`suspend-reason-${user.user_id}`}
          >
            Reason <span className="font-normal text-muted">(optional)</span>
          </label>
          <input
            id={`suspend-reason-${user.user_id}`}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            maxLength={255}
            placeholder="e.g. Repeated no-shows at pickup"
            className="mt-2 mb-3 h-12 w-full rounded-field border border-border bg-surface px-4 text-body text-ink transition-colors duration-150 placeholder:text-muted hover:border-slate focus:border-signal focus:outline-none focus-visible:border-signal focus-visible:outline-2 focus-visible:outline-signal focus-visible:outline-offset-2"
          />
          {error && (
            <div className="mb-3">
              <Notice tone="error">{error}</Notice>
            </div>
          )}
          <ConfirmAction
            label="Suspend customer"
            confirmLabel="Suspend this customer"
            consequence="They'll be signed out of the app and can't sign back in or place an order until you reinstate them."
            tone="danger"
            busy={busy}
            armed={armed}
            onArmedChange={setArmed}
            onConfirm={() => run("ban")}
          />
        </div>
      )}

      {history && history.length > 0 && (
        <div className="mt-4">
          <h4 className="mb-2 text-micro font-bold uppercase tracking-[0.06em] text-muted">
            History
          </h4>
          <ul className="flex flex-col gap-2">
            {history.map((event) => (
              <li
                key={event.id}
                className="flex items-baseline justify-between gap-3 border-l-2 border-border pl-3 text-micro"
              >
                <span className="min-w-0">
                  <span
                    className={`font-bold ${
                      event.action === "ban" ? "text-[#a3211e]" : "text-ink"
                    }`}
                  >
                    {event.action === "ban" ? "Suspended" : "Reinstated"}
                  </span>
                  {event.reason ? (
                    <span className="text-secondary"> — {event.reason}</span>
                  ) : null}
                </span>
                <span className="flex-none text-muted" title={`by ${event.actor}`}>
                  {relativeTime(event.created_at)}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

function StatCell({
  label,
  value,
  sub,
  strong,
}: {
  label: string;
  value: string;
  sub: string;
  strong?: boolean;
}) {
  return (
    <div
      className={`rounded-card border bg-surface p-4 ${
        strong ? "border-tint-border" : "border-border"
      }`}
    >
      <dt className="text-micro text-muted">{label}</dt>
      <dd
        className={`mt-1 text-body font-extrabold tracking-[-0.02em] ${
          strong ? "text-tint-ink" : "text-ink"
        }`}
      >
        {value}
      </dd>
      <p className="mt-0.5 text-micro text-secondary">{sub}</p>
    </div>
  );
}
