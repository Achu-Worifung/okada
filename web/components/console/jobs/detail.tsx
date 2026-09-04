"use client";

/**
 * One job, opened up — and what a dispatcher can do about it.
 *
 * The actions are the point. Which of them are offered comes from the delivery
 * status, and the table below mirrors `DELIVERY_TRANSITIONS` in
 * `app/modules/enums.py` rather than restating a rule of its own: the backend
 * refuses anything it does not allow, so a console offering a button that
 * always errors would be lying about what is possible, and one hiding a button
 * that would work is hiding capability.
 *
 * The distinction the copy has to carry is unassign versus cancel. They look
 * alike and are opposites: unassign keeps the job, its history and the
 * recipient's tracking link, and puts it back in the queue; cancel ends it, and
 * the person waiting for the package finds out by their link going quiet. A
 * dispatcher hovering over the button needs to know which one they have.
 */

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useCallback, useState } from "react";
import { Icon } from "@/components/icons";
import { Button, Notice, Select } from "@/components/ui";
import {
  ConfirmAction,
  DeliveryStatusPill,
  Panel,
  TrackingPanel,
  money,
  relativeTime,
} from "@/components/console/ui";
import { ApiError, fleetApi, type BoardState, type JobDetail } from "@/lib/fleet-api";
import { onSessionLost } from "@/lib/console-session";
import { useLiveQuery, POLL_FOREGROUND, POLL_ELSEWHERE } from "@/lib/live/use-live-query";
import type { DeliveryStatus } from "@/lib/admin-api";

/** Mirrors DELIVERY_TRANSITIONS. `in_transit` offers nothing: the rider is on
 *  the final leg with the parcel, and the right answer is to let them finish. */
const ALLOWED: Record<string, ReadonlySet<string>> = {
  pending: new Set(["assign", "redispatch", "cancel"]),
  accepted: new Set(["unassign", "redispatch", "cancel"]),
  picked_up: new Set(["cancel"]),
  in_transit: new Set(),
  delivered: new Set(),
  cancelled: new Set(),
  expired: new Set(),
};

export function JobDetailView({ jobId }: { jobId: string }) {
  const router = useRouter();
  const pathname = usePathname();
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [armed, setArmed] = useState<string | null>(null);
  const [rider, setRider] = useState("");

  const fetcher = useCallback(() => fleetApi.job(jobId), [jobId]);
  const polled = useLiveQuery<JobDetail>({
    fetcher,
    intervals: { foreground: POLL_FOREGROUND },
    errorMessage: "Couldn't load that job just now.",
    onAuthError: onSessionLost(router.replace, pathname),
  });

  // Who is free to take it. Only fetched while it could be assigned — the board
  // payload is the heaviest thing the console asks for, and a delivered job has
  // no use for it.
  const job = polled.data;
  const canAssign = job ? ALLOWED[job.status]?.has("assign") : false;
  const board = useLiveQuery<BoardState>({
    fetcher: fleetApi.board,
    enabled: canAssign,
    intervals: { foreground: POLL_ELSEWHERE },
  });
  const free = (board.data?.riders ?? []).filter((r) => !r.delivery_id);

  async function act(name: string, run: () => Promise<JobDetail>) {
    setBusy(name);
    setError(null);
    try {
      await run();
      setArmed(null);
      polled.refresh();
    } catch (caught) {
      setError(
        caught instanceof ApiError ? caught.message : "Something went wrong.",
      );
    } finally {
      setBusy(null);
    }
  }

  if (polled.loading && !job) {
    return <div className="h-64 animate-pulse rounded-card border border-border bg-soft" />;
  }
  if (!job) {
    return (
      <Notice tone="error">
        {polled.error ?? "That job could not be loaded."}
      </Notice>
    );
  }

  const allowed = ALLOWED[job.status] ?? new Set<string>();

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-3">
        <Link
          href="/console/jobs"
          className="inline-flex items-center gap-1.5 text-small font-bold text-secondary transition-colors hover:text-ink"
        >
          <Icon name="chevronLeft" size={16} strokeWidth={2} />
          All jobs
        </Link>
        <DeliveryStatusPill status={job.status as DeliveryStatus} />
        <span className="text-micro text-muted">
          Booked {relativeTime(job.created_at)}
        </span>
      </div>

      {error && <Notice tone="error">{error}</Notice>}

      <Panel title="The trip">
        <dl className="grid gap-4 sm:grid-cols-2">
          <Detail label="Pickup" value={job.pickup_address} />
          <Detail label="Drop-off" value={job.dropoff_address} />
          <Detail
            label="Recipient"
            value={`${job.recipient_name} · ${job.recipient_phone}`}
          />
          <Detail
            label="Rider"
            value={
              job.rider_name
                ? `${job.rider_name}${job.rider_phone ? ` · ${job.rider_phone}` : ""}`
                : "Nobody yet"
            }
          />
          <Detail label="Package" value={job.package_size} />
          <Detail
            label="Fare"
            value={`${money(job.total_fare)} · ${job.payment_method} · ${job.payment_status}`}
          />
        </dl>
      </Panel>

      {allowed.size > 0 && (
        <Panel
          title="What now"
          description="What you can do depends on where the job has got to."
        >
          <div className="flex flex-col gap-4">
            {allowed.has("assign") && (
              <div className="flex flex-wrap items-end gap-3">
                <div className="min-w-[14rem] flex-1">
                  <Select
                    label="Give it to"
                    value={rider}
                    onChange={setRider}
                    options={[
                      { value: "", label: free.length ? "Pick a rider…" : "Nobody is free" },
                      ...free.map((r) => ({
                        value: r.user_id,
                        label: `${r.name ?? "Unnamed rider"}${r.vehicle ? ` · ${r.vehicle}` : ""}`,
                      })),
                    ]}
                  />
                </div>
                <Button
                  disabled={!rider}
                  busy={busy === "assign"}
                  onClick={() =>
                    act("assign", () => fleetApi.assign(job.id, rider))
                  }
                >
                  Assign
                </Button>
              </div>
            )}

            <div className="flex flex-wrap gap-3">
              {allowed.has("unassign") && (
                <ConfirmAction
                  label="Take off rider"
                  confirmLabel="Yes, take it off them"
                  // The whole reason unassign exists rather than a cancel and a
                  // re-book. A dispatcher hesitating over this button is
                  // hesitating over exactly this question.
                  consequence="The job goes back in the queue keeping its number, and the recipient's tracking link carries on working. This is not a cancel."
                  busy={busy === "unassign"}
                  armed={armed === "unassign"}
                  onArmedChange={(on) => setArmed(on ? "unassign" : null)}
                  onConfirm={() =>
                    act("unassign", () => fleetApi.unassign(job.id))
                  }
                />
              )}
              {allowed.has("redispatch") && (
                <Button
                  variant="secondary"
                  busy={busy === "redispatch"}
                  onClick={() =>
                    act("redispatch", () => fleetApi.redispatch(job.id))
                  }
                >
                  Try again
                </Button>
              )}
              {allowed.has("cancel") && (
                <ConfirmAction
                  label="Cancel the job"
                  confirmLabel="Yes, cancel it"
                  tone="danger"
                  consequence="The job ends here and the recipient's tracking link stops. If you only want a different rider, take them off instead."
                  busy={busy === "cancel"}
                  armed={armed === "cancel"}
                  onArmedChange={(on) => setArmed(on ? "cancel" : null)}
                  onConfirm={() => act("cancel", () => fleetApi.cancel(job.id))}
                />
              )}
            </div>
          </div>
        </Panel>
      )}

      {job.status === "in_transit" && (
        <Notice tone="info" icon="bike">
          Your rider is on the last leg with this package. Nothing can be
          changed now — call them if something has gone wrong.
        </Notice>
      )}

      <TrackingPanel deliveryId={job.id} />

      <Panel title="What has happened">
        <ol className="space-y-3">
          {job.events.map((event, index) => (
            <li key={index} className="flex gap-3">
              <span className="mt-1.5 h-2 w-2 flex-none rounded-full bg-signal" />
              <div className="min-w-0">
                <p className="text-small font-bold text-ink">
                  {event.status.replace(/_/g, " ")}
                </p>
                <p className="text-micro text-muted">
                  {relativeTime(event.created_at)}
                  {event.note ? ` · ${event.note}` : ""}
                </p>
              </div>
            </li>
          ))}
        </ol>
      </Panel>
    </div>
  );
}

function Detail({ label, value }: { label: string; value: string }) {
  return (
    <div className="min-w-0">
      <dt className="text-micro font-bold uppercase tracking-[0.06em] text-muted">
        {label}
      </dt>
      <dd className="mt-1 truncate text-small text-ink">{value}</dd>
    </div>
  );
}
