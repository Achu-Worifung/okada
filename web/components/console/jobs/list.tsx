"use client";

/**
 * Every job this fleet has, filterable and searchable.
 *
 * Built from the same primitives the admin console's orders panel uses —
 * `SearchInput`, `FilterChips`, `Pager`, `RefreshBar`, `DeliveryStatusPill` —
 * with two deliberate differences.
 *
 * **It polls through `useLiveQuery`** rather than the hand-rolled interval that
 * panel carries, so it stops dead on a hidden tab and cannot have a slow
 * response overwrite a newer one. A dispatcher works this list on a phone, on
 * mobile data that is metered and often scarce.
 *
 * **A row is a link, not an accordion.** The admin panel expands a row in
 * place, which is right for an operator scanning the whole platform. A
 * dispatcher needs a job they can refresh, bookmark, and paste into a WhatsApp
 * thread — so the detail is a page with a URL, and the actions live there.
 */

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { Icon } from "@/components/icons";
import { Notice } from "@/components/ui";
import {
  DeliveryStatusPill,
  EmptyState,
  FilterChips,
  Pager,
  RefreshBar,
  SearchInput,
  money,
  relativeTime,
} from "@/components/console/ui";
import { fleetApi, type BoardJobRow, type JobPage } from "@/lib/fleet-api";
import { onSessionLost } from "@/lib/console-session";
import { useLiveQuery, POLL_FOREGROUND } from "@/lib/live/use-live-query";
import type { DeliveryStatus } from "@/lib/admin-api";

const PAGE = 20;

const STATUS_FILTERS = [
  { id: "", label: "All" },
  // "Finding rider" rather than "Pending": the status names what the system is
  // doing, and this names what the dispatcher is waiting for.
  { id: "pending", label: "Finding rider" },
  { id: "accepted", label: "Accepted" },
  { id: "picked_up", label: "Picked up" },
  { id: "in_transit", label: "In transit" },
  { id: "delivered", label: "Delivered" },
  { id: "cancelled", label: "Cancelled" },
  { id: "expired", label: "Expired" },
] as const;

export function JobsList() {
  const router = useRouter();
  const pathname = usePathname();
  const [status, setStatus] = useState("");
  const [query, setQuery] = useState("");
  const [debounced, setDebounced] = useState("");
  const [offset, setOffset] = useState(0);
  const [live, setLive] = useState(true);

  // Debounced so each keystroke is not a request. Resetting the offset with it
  // matters: searching from page 3 and staying on page 3 shows an empty list
  // that reads as "nothing matched".
  useEffect(() => {
    const timer = window.setTimeout(() => {
      setDebounced(query);
      setOffset(0);
    }, 300);
    return () => window.clearTimeout(timer);
  }, [query]);

  const fetcher = useCallback(
    () =>
      fleetApi.jobs({
        status: status || undefined,
        q: debounced || undefined,
        limit: PAGE,
        offset,
      }),
    [status, debounced, offset],
  );

  const polled = useLiveQuery<JobPage>({
    fetcher,
    watching: live,
    intervals: { foreground: POLL_FOREGROUND },
    errorMessage: "Couldn't load your jobs just now.",
    onAuthError: onSessionLost(router.replace, pathname),
  });

  const items = polled.data?.items ?? [];

  return (
    <div>
      <div className="flex flex-col gap-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <SearchInput
            value={query}
            onChange={setQuery}
            placeholder="Search address, recipient or rider"
          />
          <RefreshBar
            live={live}
            onToggle={() => setLive((value) => !value)}
            onRefresh={polled.refresh}
            updatedAt={polled.lastUpdated ? new Date(polled.lastUpdated) : null}
            busy={polled.refreshing}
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

      {polled.error && (
        <div className="mt-5">
          <Notice tone="error">{polled.error}</Notice>
        </div>
      )}

      {items.length === 0 && !polled.loading ? (
        <div className="mt-6">
          <EmptyState
            icon="package"
            title={debounced || status ? "Nothing matches" : "No jobs yet"}
            body={
              debounced || status
                ? "Try a different filter, or clear the search."
                : "Book one by hand, import a spreadsheet, or let your customers' orders arrive through the API."
            }
          />
        </div>
      ) : (
        <ul className="mt-6 flex flex-col gap-3">
          {items.map((job) => (
            <JobRow key={job.id} job={job} />
          ))}
        </ul>
      )}

      {polled.data && (
        <Pager
          offset={offset}
          limit={PAGE}
          total={polled.data.total}
          onOffset={setOffset}
        />
      )}
    </div>
  );
}

function JobRow({ job }: { job: BoardJobRow }) {
  return (
    <li className="overflow-hidden rounded-card border border-border bg-surface">
      <Link
        href={`/console/jobs/${job.id}`}
        className="flex w-full items-center gap-4 p-4 text-left transition-colors duration-150 hover:bg-soft"
      >
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <DeliveryStatusPill status={job.status as DeliveryStatus} />
            <span className="text-micro text-muted">
              {relativeTime(job.created_at)}
            </span>
          </div>
          <p className="mt-2 truncate text-body font-semibold text-ink">
            {job.pickup_address} <span className="text-muted">→</span>{" "}
            {job.dropoff_address}
          </p>
          <p className="mt-1 truncate text-micro text-secondary">
            {job.recipient_name}
            {" · "}
            {job.rider_name ? `Rider: ${job.rider_name}` : "No rider yet"}
          </p>
        </div>
        <span className="flex-none text-body font-bold text-ink">
          {money(job.total_fare)}
        </span>
        <Icon
          name="chevronRight"
          size={18}
          strokeWidth={2}
          className="flex-none text-muted"
        />
      </Link>
    </li>
  );
}
