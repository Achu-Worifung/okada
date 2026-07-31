"use client";

import { useCallback, useEffect, useState } from "react";
import { Notice } from "@/components/developers/ui";
import {
  EmptyState,
  FilterChips,
  Pager,
  SearchInput,
  VerificationPill,
  money,
  relativeTime,
} from "@/components/admin/ui";
import { Icon } from "@/components/icons";
import {
  ApiError,
  adminApi,
  fetchDocumentObjectUrl,
  type AdminDriver,
  type AdminDriverDocument,
  type AdminDriverPage,
  type DocumentStatus,
  type VerificationStatus,
} from "@/lib/admin-api";

const PAGE = 20;

const VERIFY_FILTERS: { id: VerificationStatus | ""; label: string }[] = [
  { id: "", label: "All drivers" },
  { id: "pending", label: "Awaiting review" },
  { id: "action_needed", label: "Action needed" },
  { id: "approved", label: "Approved" },
  { id: "incomplete", label: "Incomplete" },
];

const DOC_LABELS: Record<string, string> = {
  ghana_card: "Ghana Card",
  license: "Driver's licence",
  insurance: "Insurance",
  selfie: "Selfie",
};

/**
 * The driver roster and onboarding queue: search and page the full roster from
 * the server, and (for the review workflow) narrow the visible page to a
 * verification state. Each driver expands to their submitted documents, viewable
 * inline and approvable/rejectable in place.
 */
export function DriversPanel({
  adminKey,
  onAuthError,
  onReviewed,
}: {
  adminKey: string;
  onAuthError: () => void;
  onReviewed: () => void;
}) {
  const [query, setQuery] = useState("");
  const [debounced, setDebounced] = useState("");
  const [verify, setVerify] = useState<VerificationStatus | "">("");
  const [offset, setOffset] = useState(0);

  const [page, setPage] = useState<AdminDriverPage | null>(null);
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
      const result = await adminApi.drivers(adminKey, {
        q: debounced || undefined,
        limit: PAGE,
        offset,
      });
      setPage(result);
      setError(null);
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 403) return onAuthError();
      setError(caught instanceof ApiError ? caught.message : "Could not load drivers.");
    } finally {
      setBusy(false);
    }
  }, [adminKey, debounced, offset, onAuthError]);

  useEffect(() => {
    load();
  }, [load]);

  /** Replace one driver in place after a review, without a full reload flash. */
  const patchDriver = useCallback((updated: AdminDriver) => {
    setPage((cur) =>
      cur
        ? {
            ...cur,
            items: cur.items.map((d) => (d.user_id === updated.user_id ? updated : d)),
          }
        : cur,
    );
    onReviewed();
  }, [onReviewed]);

  const all = page?.items ?? [];
  const items = verify ? all.filter((d) => d.verification_status === verify) : all;
  const filtered = verify !== "";

  return (
    <div>
      <div className="flex flex-col gap-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <SearchInput
            value={query}
            onChange={setQuery}
            placeholder="Search by name or phone"
          />
          <button
            type="button"
            onClick={load}
            aria-label="Refresh drivers"
            className="inline-flex h-9 w-9 items-center justify-center rounded-field border border-border text-secondary transition-colors duration-150 hover:border-slate hover:text-ink"
          >
            <Icon name="refresh" size={16} strokeWidth={2.2} className={busy ? "animate-spin" : ""} />
          </button>
        </div>
        <FilterChips
          options={VERIFY_FILTERS}
          active={verify}
          onChange={(id) => setVerify(id)}
        />
        {filtered && (
          <p className="text-micro text-muted">
            Filtering this page of the roster by state. Clear the filter or search
            to see everyone.
          </p>
        )}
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
            title="No drivers here"
            body="No drivers match this view yet. Drivers appear once they switch to rider mode in the app."
          />
        </div>
      ) : (
        <ul className="mt-6 flex flex-col gap-3">
          {items.map((driver) => (
            <DriverRow
              key={driver.user_id}
              driver={driver}
              adminKey={adminKey}
              expanded={expanded === driver.user_id}
              onToggle={() =>
                setExpanded((cur) => (cur === driver.user_id ? null : driver.user_id))
              }
              onAuthError={onAuthError}
              onReviewed={patchDriver}
            />
          ))}
        </ul>
      )}

      {page && !filtered && (
        <Pager offset={offset} limit={PAGE} total={page.total} onOffset={setOffset} />
      )}
    </div>
  );
}

function DriverRow({
  driver,
  adminKey,
  expanded,
  onToggle,
  onAuthError,
  onReviewed,
}: {
  driver: AdminDriver;
  adminKey: string;
  expanded: boolean;
  onToggle: () => void;
  onAuthError: () => void;
  onReviewed: (updated: AdminDriver) => void;
}) {
  const initial =
    driver.avatar_initial ?? driver.name?.trim().charAt(0).toUpperCase() ?? "?";

  return (
    <li className="overflow-hidden rounded-card border border-border bg-surface">
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={expanded}
        className="flex w-full items-center gap-4 p-4 text-left transition-colors duration-150 hover:bg-soft"
      >
        <span className="relative grid h-11 w-11 flex-none place-items-center rounded-full bg-tint text-body font-extrabold text-tint-ink">
          {initial}
          {driver.is_online && (
            <span
              className="absolute -bottom-0.5 -right-0.5 h-3 w-3 rounded-full border-2 border-surface bg-signal"
              aria-label="Online"
            />
          )}
        </span>
        <div className="min-w-0 flex-1">
          <p className="truncate text-body font-semibold text-ink">
            {driver.name ?? "Unnamed driver"}
          </p>
          <p className="mt-0.5 truncate text-micro text-secondary">
            {driver.phone}
            {driver.vehicle ? ` · ${driver.vehicle}` : ""}
            {" · joined "}
            {relativeTime(driver.joined_at)}
          </p>
        </div>
        <div className="hidden flex-none text-right sm:block">
          <p className="text-small font-bold text-ink">{driver.completed_deliveries}</p>
          <p className="text-micro text-muted">deliveries</p>
        </div>
        <div className="hidden flex-none text-right md:block">
          <p className="text-small font-bold text-ink">{money(driver.total_earned)}</p>
          <p className="text-micro text-muted">earned</p>
        </div>
        <VerificationPill status={driver.verification_status} />
        <Icon
          name="chevronDown"
          size={18}
          strokeWidth={2}
          className={`flex-none text-muted transition-transform duration-200 ${expanded ? "rotate-180" : ""}`}
        />
      </button>

      {expanded && (
        <DriverDocuments
          driver={driver}
          adminKey={adminKey}
          onAuthError={onAuthError}
          onReviewed={onReviewed}
        />
      )}
    </li>
  );
}

function DriverDocuments({
  driver,
  adminKey,
  onAuthError,
  onReviewed,
}: {
  driver: AdminDriver;
  adminKey: string;
  onAuthError: () => void;
  onReviewed: (updated: AdminDriver) => void;
}) {
  async function afterReview() {
    try {
      onReviewed(await adminApi.driver(adminKey, driver.user_id));
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 403) onAuthError();
    }
  }

  return (
    <div className="border-t border-divider bg-soft/40 p-4 sm:p-5">
      <div className="mb-3 flex items-center justify-between gap-3">
        <h3 className="text-micro font-bold uppercase tracking-[0.06em] text-muted">
          Verification documents
        </h3>
        <span className="text-micro text-muted">
          {driver.documents.length} on file
        </span>
      </div>

      {driver.documents.length === 0 ? (
        <p className="rounded-field border border-dashed border-border bg-surface px-4 py-6 text-center text-small text-secondary">
          This driver hasn&rsquo;t uploaded any documents yet.
        </p>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2">
          {driver.documents.map((doc) => (
            <DocumentCard
              key={doc.id}
              doc={doc}
              adminKey={adminKey}
              onReviewed={afterReview}
              onAuthError={onAuthError}
            />
          ))}
        </div>
      )}
    </div>
  );
}

function DocumentCard({
  doc,
  adminKey,
  onReviewed,
  onAuthError,
}: {
  doc: AdminDriverDocument;
  adminKey: string;
  onReviewed: () => void;
  onAuthError: () => void;
}) {
  const [preview, setPreview] = useState<string | null>(null);
  const [loadingFile, setLoadingFile] = useState(false);
  const [rejecting, setRejecting] = useState(false);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Revoke the blob URL when the card unmounts.
  useEffect(() => {
    return () => {
      if (preview) URL.revokeObjectURL(preview);
    };
  }, [preview]);

  async function view() {
    if (preview) {
      URL.revokeObjectURL(preview);
      setPreview(null);
      return;
    }
    setLoadingFile(true);
    setError(null);
    try {
      setPreview(await fetchDocumentObjectUrl(adminKey, doc.id));
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 403) return onAuthError();
      setError("Could not load the file.");
    } finally {
      setLoadingFile(false);
    }
  }

  async function review(status: DocumentStatus) {
    setBusy(true);
    setError(null);
    try {
      await adminApi.reviewDocument(adminKey, doc.id, {
        status,
        note: status === "rejected" ? note.trim() || null : null,
      });
      setRejecting(false);
      setNote("");
      onReviewed();
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 403) return onAuthError();
      setError(caught instanceof ApiError ? caught.message : "Could not save the review.");
    } finally {
      setBusy(false);
    }
  }

  const badge = {
    approved: "bg-tint text-tint-ink",
    rejected: "bg-[#fdf3f2] text-[#a3211e]",
    pending: "bg-[#fbf1de] text-[#8a5e13]",
  }[doc.status];

  return (
    <div className="rounded-card border border-border bg-surface p-4">
      <div className="flex items-center justify-between gap-2">
        <p className="text-small font-bold text-ink">
          {DOC_LABELS[doc.type] ?? doc.type.replace(/_/g, " ")}
        </p>
        <span className={`rounded-full px-2 py-0.5 text-[0.6875rem] font-bold ${badge}`}>
          {doc.status}
        </span>
      </div>

      {doc.note && (
        <p className="mt-2 rounded-field bg-[#fdf3f2] px-3 py-2 text-micro text-[#a3211e]">
          {doc.note}
        </p>
      )}

      <button
        type="button"
        onClick={view}
        className="mt-3 inline-flex items-center gap-1.5 text-small font-bold text-signal transition-colors hover:text-[#00693c]"
      >
        <Icon name={preview ? "chevronDown" : "arrowRight"} size={15} strokeWidth={2.2} />
        {loadingFile ? "Loading…" : preview ? "Hide document" : "View document"}
      </button>

      {preview && (
        <div className="mt-3 overflow-hidden rounded-field border border-border bg-soft">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src={preview}
            alt={`${DOC_LABELS[doc.type] ?? doc.type} document`}
            className="max-h-72 w-full object-contain"
          />
        </div>
      )}

      {error && <p className="mt-2 text-micro font-semibold text-[#a3211e]">{error}</p>}

      {rejecting ? (
        <div className="mt-3 flex flex-col gap-2">
          <input
            type="text"
            value={note}
            onChange={(e) => setNote(e.target.value)}
            maxLength={255}
            placeholder="Reason (shown to the driver)"
            autoFocus
            className="h-10 w-full rounded-field border border-border bg-surface px-3 text-small text-ink placeholder:text-muted focus:border-signal focus:outline-none"
          />
          <div className="flex gap-2">
            <button
              type="button"
              disabled={busy}
              onClick={() => review("rejected")}
              className="inline-flex h-9 items-center rounded-button border border-[#f0cfce] px-3.5 text-small font-bold text-[#a3211e] transition-colors hover:bg-[#fdf3f2] disabled:opacity-55"
            >
              {busy ? "Working…" : "Confirm reject"}
            </button>
            <button
              type="button"
              onClick={() => setRejecting(false)}
              className="inline-flex h-9 items-center rounded-button px-3 text-small font-bold text-secondary hover:text-ink"
            >
              Cancel
            </button>
          </div>
        </div>
      ) : (
        <div className="mt-3 flex gap-2">
          <button
            type="button"
            disabled={busy || doc.status === "approved"}
            onClick={() => review("approved")}
            className="inline-flex h-9 items-center gap-1.5 rounded-button bg-signal px-3.5 text-small font-bold text-white transition-colors hover:bg-[#00693c] disabled:pointer-events-none disabled:opacity-45"
          >
            <Icon name="check" size={15} strokeWidth={2.4} />
            Approve
          </button>
          <button
            type="button"
            disabled={busy || doc.status === "rejected"}
            onClick={() => setRejecting(true)}
            className="inline-flex h-9 items-center rounded-button border border-border px-3.5 text-small font-bold text-ink transition-colors hover:border-slate disabled:pointer-events-none disabled:opacity-45"
          >
            Reject
          </button>
        </div>
      )}
    </div>
  );
}
