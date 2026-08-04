"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Button, Notice } from "@/components/developers/ui";
import {
  EmptyState,
  FilterChips,
  Pager,
  RefreshBar,
  TrackingRefChip,
  money,
  relativeTime,
} from "@/components/admin/ui";
import { Icon } from "@/components/icons";
import {
  ApiError,
  adminApi,
  type AdminDispute,
  type AdminDisputePage,
  type DisputeReason,
  type DisputeStatus,
} from "@/lib/admin-api";

const PAGE = 20;
const POLL_MS = 15000;

const STATUS_FILTERS = [
  { id: "", label: "All" },
  { id: "open", label: "Open" },
  { id: "under_review", label: "Under review" },
  { id: "resolved", label: "Resolved" },
  { id: "dismissed", label: "Dismissed" },
] as const;

const REASON_LABELS: Record<DisputeReason, string> = {
  damaged: "Package damaged",
  lost: "Package lost",
  not_delivered: "Not delivered",
  late: "Unreasonably late",
  rude_behaviour: "Rude behaviour",
  unsafe_riding: "Unsafe riding",
  overcharged: "Overcharged",
  other: "Other",
};

/**
 * The disputes queue: every rider dispute a sender has filed, filterable by
 * review state and auto-refreshing while "Live". A row expands to the full
 * complaint and the resolve controls — close it, dismiss it, or ban the rider
 * in the same step.
 */
export function DisputesPanel({
  adminKey,
  onAuthError,
  onResolved,
}: {
  adminKey: string;
  onAuthError: () => void;
  /** Bump the overview so the tab badge tracks the open count. */
  onResolved: () => void;
}) {
  const [status, setStatus] = useState<string>("");
  const [offset, setOffset] = useState(0);
  const [live, setLive] = useState(true);

  const [page, setPage] = useState<AdminDisputePage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [updatedAt, setUpdatedAt] = useState<Date | null>(null);
  const [expanded, setExpanded] = useState<string | null>(null);

  const load = useCallback(async () => {
    setBusy(true);
    try {
      const result = await adminApi.disputes(adminKey, {
        status: status || undefined,
        limit: PAGE,
        offset,
      });
      setPage(result);
      setUpdatedAt(new Date());
      setError(null);
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 403) return onAuthError();
      setError(caught instanceof ApiError ? caught.message : "Could not load disputes.");
    } finally {
      setBusy(false);
    }
  }, [adminKey, status, offset, onAuthError]);

  useEffect(() => {
    load();
  }, [load]);

  const loadRef = useRef(load);
  loadRef.current = load;
  useEffect(() => {
    if (!live) return;
    const id = window.setInterval(() => loadRef.current(), POLL_MS);
    return () => window.clearInterval(id);
  }, [live]);

  const afterResolve = useCallback(() => {
    load();
    onResolved();
  }, [load, onResolved]);

  const items = page?.items ?? [];

  return (
    <div>
      <div className="flex flex-col gap-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="text-small text-secondary">
            {page ? (
              <>
                <span className="font-bold text-ink">{page.open_total}</span> awaiting
                review
              </>
            ) : (
              "Loading…"
            )}
          </p>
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
            icon="shield"
            title="No disputes here"
            body="Nothing for this filter. A dispute appears the moment a sender reports a problem with the rider on one of their deliveries."
          />
        </div>
      ) : (
        <ul className="mt-6 flex flex-col gap-3">
          {items.map((dispute) => (
            <DisputeRow
              key={dispute.id}
              dispute={dispute}
              adminKey={adminKey}
              expanded={expanded === dispute.id}
              onToggle={() =>
                setExpanded((cur) => (cur === dispute.id ? null : dispute.id))
              }
              onAuthError={onAuthError}
              onResolved={afterResolve}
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

function DisputeStatusPill({ status }: { status: DisputeStatus }) {
  const tone = {
    open: "bg-[#fdf3f2] text-[#a3211e]",
    under_review: "bg-[#fbf1de] text-[#8a5e13]",
    resolved: "bg-tint text-tint-ink",
    dismissed: "bg-soft text-slate",
  }[status];
  return (
    <span
      className={`inline-flex items-center rounded-full px-2 py-0.5 text-micro font-bold ${tone}`}
    >
      {status.replace(/_/g, " ")}
    </span>
  );
}

function DisputeRow({
  dispute,
  adminKey,
  expanded,
  onToggle,
  onAuthError,
  onResolved,
}: {
  dispute: AdminDispute;
  adminKey: string;
  expanded: boolean;
  onToggle: () => void;
  onAuthError: () => void;
  onResolved: () => void;
}) {
  const open = dispute.status === "open" || dispute.status === "under_review";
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
            <DisputeStatusPill status={dispute.status} />
            <span className="rounded-full bg-soft px-2 py-0.5 text-micro font-bold text-slate">
              {REASON_LABELS[dispute.reason]}
            </span>
            {dispute.rider_banned && (
              <span className="rounded-full bg-[#fdf3f2] px-2 py-0.5 text-micro font-bold text-[#a3211e]">
                Rider banned
              </span>
            )}
            <TrackingRefChip deliveryId={dispute.delivery_id} />
            <span className="text-micro text-muted">
              {relativeTime(dispute.created_at)}
            </span>
          </div>
          <p className="mt-2 truncate text-body font-semibold text-ink">
            {dispute.sender_name ?? "Sender"}{" "}
            <span className="text-muted">vs.</span>{" "}
            {dispute.rider_name ?? "Rider"}
          </p>
          <p className="mt-1 line-clamp-1 text-micro text-secondary">
            {dispute.description}
          </p>
        </div>
        <Icon
          name="chevronDown"
          size={18}
          strokeWidth={2}
          className={`flex-none text-muted transition-transform duration-200 ${expanded ? "rotate-180" : ""}`}
        />
      </button>

      {expanded && (
        <DisputeDetail
          dispute={dispute}
          adminKey={adminKey}
          canResolve={open}
          onAuthError={onAuthError}
          onResolved={onResolved}
        />
      )}
    </li>
  );
}

function DisputeDetail({
  dispute,
  adminKey,
  canResolve,
  onAuthError,
  onResolved,
}: {
  dispute: AdminDispute;
  adminKey: string;
  canResolve: boolean;
  onAuthError: () => void;
  onResolved: () => void;
}) {
  return (
    <div className="grid gap-6 border-t border-divider bg-soft/40 p-4 sm:grid-cols-2 sm:p-5">
      <div>
        <h3 className="text-micro font-bold uppercase tracking-[0.06em] text-muted">
          Complaint
        </h3>
        <p className="mt-2 whitespace-pre-wrap rounded-field bg-surface p-3 text-small text-secondary">
          {dispute.description}
        </p>

        <h3 className="mt-5 text-micro font-bold uppercase tracking-[0.06em] text-muted">
          Order
        </h3>
        <p className="mt-2 text-small text-ink">
          {dispute.pickup_address} <span className="text-muted">→</span>{" "}
          {dispute.dropoff_address}
        </p>
        <p className="mt-1 text-micro text-muted">
          {money(dispute.total_fare)} · order {dispute.delivery_status.replace(/_/g, " ")}
        </p>

        <h3 className="mt-5 text-micro font-bold uppercase tracking-[0.06em] text-muted">
          Contacts
        </h3>
        <dl className="mt-2 flex flex-col gap-1.5 text-small">
          <div className="flex items-center justify-between gap-4">
            <dt className="text-secondary">Sender</dt>
            <dd className="font-semibold text-ink">
              {dispute.sender_name ?? "—"}
              {dispute.sender_phone ? ` · ${dispute.sender_phone}` : ""}
            </dd>
          </div>
          <div className="flex items-center justify-between gap-4">
            <dt className="text-secondary">Rider</dt>
            <dd className="font-semibold text-ink">
              {dispute.rider_name ?? "—"}
              {dispute.rider_phone ? ` · ${dispute.rider_phone}` : ""}
            </dd>
          </div>
        </dl>
      </div>

      <div>
        {canResolve ? (
          <ResolveForm
            dispute={dispute}
            adminKey={adminKey}
            onAuthError={onAuthError}
            onResolved={onResolved}
          />
        ) : (
          <div>
            <h3 className="text-micro font-bold uppercase tracking-[0.06em] text-muted">
              Outcome
            </h3>
            <p className="mt-2 text-small font-bold capitalize text-ink">
              {dispute.status}
              {dispute.resolved_at ? ` · ${relativeTime(dispute.resolved_at)}` : ""}
            </p>
            {dispute.resolution_note && (
              <p className="mt-2 rounded-field bg-surface p-3 text-small text-secondary">
                {dispute.resolution_note}
              </p>
            )}
            {dispute.rider_banned && (
              <p className="mt-3 rounded-field bg-[#fdf3f2] px-3 py-2 text-small font-semibold text-[#a3211e]">
                This rider is currently banned.
              </p>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

function ResolveForm({
  dispute,
  adminKey,
  onAuthError,
  onResolved,
}: {
  dispute: AdminDispute;
  adminKey: string;
  onAuthError: () => void;
  onResolved: () => void;
}) {
  const [note, setNote] = useState("");
  const [banRider, setBanRider] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function resolve(status: DisputeStatus) {
    setBusy(true);
    setError(null);
    try {
      await adminApi.resolveDispute(adminKey, dispute.id, {
        status,
        note: note.trim() || null,
        // Only offer a ban when actually resolving (upholding) the complaint.
        ban_rider: status === "resolved" ? banRider : false,
      });
      onResolved();
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 403) return onAuthError();
      setError(caught instanceof ApiError ? caught.message : "Could not resolve.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <h3 className="text-micro font-bold uppercase tracking-[0.06em] text-muted">
        Resolve
      </h3>

      <label className="mt-3 block text-small font-bold text-ink" htmlFor={`note-${dispute.id}`}>
        Note{" "}
        <span className="font-normal text-muted">(kept on the case)</span>
      </label>
      <textarea
        id={`note-${dispute.id}`}
        value={note}
        onChange={(e) => setNote(e.target.value)}
        rows={3}
        maxLength={500}
        placeholder="What did you find, and what did you do?"
        className="mt-2 w-full rounded-field border border-border bg-surface px-4 py-3 text-body text-ink transition-colors duration-150 placeholder:text-muted hover:border-slate focus:border-signal focus:outline-none focus-visible:border-signal focus-visible:outline-2 focus-visible:outline-signal focus-visible:outline-offset-2"
      />

      {!dispute.rider_banned && (
        <label className="mt-3 flex items-start gap-2.5 text-small text-ink">
          <input
            type="checkbox"
            checked={banRider}
            onChange={(e) => setBanRider(e.target.checked)}
            className="mt-0.5 h-4 w-4 flex-none accent-[#a3211e]"
          />
          <span>
            Ban this rider when resolving
            <span className="block text-micro text-muted">
              They&rsquo;re knocked offline and can&rsquo;t take jobs until unbanned.
            </span>
          </span>
        </label>
      )}

      {error && (
        <div className="mt-3">
          <Notice tone="error">{error}</Notice>
        </div>
      )}

      <div className="mt-4 flex flex-wrap items-center gap-2">
        <Button
          type="button"
          variant={banRider ? "danger" : "primary"}
          busy={busy}
          onClick={() => resolve("resolved")}
        >
          {banRider ? "Resolve & ban rider" : "Resolve"}
        </Button>
        <Button
          type="button"
          variant="secondary"
          disabled={busy}
          onClick={() => resolve("dismissed")}
        >
          Dismiss
        </Button>
      </div>
    </div>
  );
}
