"use client";

/**
 * What is going wrong right now, above everything else on the board.
 *
 * The console's job is not to list every job — a dispatcher who wanted a list
 * already has one. It is to show the ones that need a human, which is a much
 * smaller set and the only one worth the top of a screen. `GET
 * /fleet/jobs/exceptions` returns four labelled buckets and a **de-duplicated**
 * total; the strip reads that total for its headline rather than summing the
 * buckets, because a job that is both late and stuck is one thing to deal with
 * and counting it twice would overstate the morning.
 *
 * Collapsed by default, and quiet when there is nothing wrong: a strip that
 * shouts on a good morning is a strip a dispatcher learns to ignore, and then
 * it is not there on the bad one.
 */

import { useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { Icon } from "@/components/icons";
import type { IconName } from "@/components/icons";
import { DeliveryStatusPill, relativeTime } from "@/components/console/ui";
import { fleetApi, type BoardJobRow, type JobExceptions } from "@/lib/fleet-api";
import { useLiveQuery, POLL_ELSEWHERE } from "@/lib/live/use-live-query";
import { onSessionLost } from "@/lib/console-session";
import type { DeliveryStatus } from "@/lib/admin-api";

/** Slower than the board itself: an exception is minutes old by definition —
 *  every bucket is bounded by a threshold measured in tens of minutes — so
 *  polling it at board speed would be requests spent to learn nothing. */
const EXCEPTIONS_MS = 60_000;

type BucketId = keyof Omit<JobExceptions, "total">;

const BUCKETS: {
  id: BucketId;
  label: string;
  icon: IconName;
  /** What the dispatcher would actually do about it — the reason each bucket
   *  is separate rather than one "problems" count. */
  hint: string;
}[] = [
  {
    id: "unassigned",
    label: "Nobody took it",
    icon: "package",
    hint: "The dispatch loop has had its chance. Someone has to be phoned.",
  },
  {
    id: "late",
    label: "Past its time",
    icon: "clock",
    hint: "Promised for a time that has passed.",
  },
  {
    id: "stuck",
    label: "Gone quiet",
    icon: "alert",
    hint: "A rider holds it but nothing has happened for a while.",
  },
  {
    id: "failed",
    label: "Failed today",
    icon: "x",
    hint: "Cancelled or expired in the last day — still someone's problem.",
  },
];

export function ExceptionsStrip() {
  const router = useRouter();
  const pathname = usePathname();
  const [open, setOpen] = useState<BucketId | null>(null);
  const polled = useLiveQuery<JobExceptions>({
    fetcher: fleetApi.exceptions,
    intervals: { foreground: EXCEPTIONS_MS, background: POLL_ELSEWHERE },
    errorMessage: "Couldn't check for problems just now.",
    onAuthError: onSessionLost(router.replace, pathname),
  });

  // Nothing to say until the first response. The strip sits above the board, so
  // a placeholder that appears and then vanishes would shove the map down under
  // the dispatcher's eyes — the same reason the tracking map holds its space.
  if (!polled.data) return null;

  const data = polled.data;
  const shown = open ? data[open] : null;

  if (data.total === 0) {
    return (
      <div className="flex items-center gap-2 rounded-card border border-border bg-surface px-4 py-3">
        <Icon name="check" size={16} strokeWidth={2} className="text-signal" />
        <p className="text-small text-secondary">
          Nothing needs you. Every job is moving.
        </p>
      </div>
    );
  }

  return (
    <div className="rounded-card border border-border bg-surface">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2 border-b border-border px-4 py-3">
        <Icon name="alert" size={16} strokeWidth={2} className="text-[#a3211e]" />
        <p className="text-small font-bold text-ink">
          {data.total} {data.total === 1 ? "job needs" : "jobs need"} you
        </p>
        <p className="text-micro text-muted">
          Counted once each, however many lists they appear in.
        </p>
      </div>

      <div className="grid gap-px bg-border sm:grid-cols-4">
        {BUCKETS.map((bucket) => {
          const count = data[bucket.id].length;
          const active = open === bucket.id;
          return (
            <button
              key={bucket.id}
              type="button"
              // A bucket with nothing in it is still readable — it is evidence
              // that we looked — but there is nothing to expand.
              disabled={count === 0}
              aria-expanded={active}
              onClick={() => setOpen(active ? null : bucket.id)}
              className={`flex items-center justify-between gap-3 px-4 py-3 text-left transition-colors ${
                active ? "bg-tint" : "bg-surface"
              } ${count === 0 ? "cursor-default" : "hover:bg-soft"}`}
            >
              <span className="min-w-0">
                <span className="flex items-center gap-2">
                  <Icon
                    name={bucket.icon}
                    size={15}
                    strokeWidth={2}
                    className={count > 0 ? "text-[#a3211e]" : "text-muted"}
                  />
                  <span className="truncate text-micro font-bold uppercase tracking-[0.06em] text-muted">
                    {bucket.label}
                  </span>
                </span>
                <span className="mt-1 block truncate text-micro text-secondary">
                  {bucket.hint}
                </span>
              </span>
              <span
                className={`text-title font-extrabold ${
                  count > 0 ? "text-ink" : "text-muted"
                }`}
              >
                {count}
              </span>
            </button>
          );
        })}
      </div>

      {shown && shown.length > 0 && (
        <ul className="divide-y divide-border px-4">
          {shown.map((job) => (
            <ExceptionRow key={job.id} job={job} />
          ))}
        </ul>
      )}
    </div>
  );
}

function ExceptionRow({ job }: { job: BoardJobRow }) {
  return (
    <li className="flex flex-wrap items-center justify-between gap-3 py-3">
      <div className="min-w-0">
        <p className="truncate text-small font-bold text-ink">
          {job.dropoff_address}
        </p>
        <p className="truncate text-micro text-muted">
          {job.recipient_name} · {job.rider_name ?? "no rider"} ·{" "}
          {relativeTime(job.created_at)}
        </p>
      </div>
      <div className="flex items-center gap-3">
        <DeliveryStatusPill status={job.status as DeliveryStatus} />
        <a
          href={`/console/jobs/${job.id}/`}
          className="text-micro font-bold text-signal underline underline-offset-2"
        >
          Open
        </a>
      </div>
    </li>
  );
}
