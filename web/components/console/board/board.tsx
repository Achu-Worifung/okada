"use client";

/**
 * The live board.
 *
 * The screen this whole pivot is aimed at: a fleet owner watching their own
 * riders move, and putting a job on one of them. Everything before it was
 * foundation.
 *
 * Three sources feed it, in this order for a reason:
 *
 *   1. `GET /fleet/board` for the first paint — riders and jobs in one payload,
 *      so the dots and the queue can never disagree about who is carrying what.
 *   2. The socket, for movement. Sixty riders heartbeating cannot be polled.
 *   3. `useLiveQuery`, as the fallback and the periodic re-sync. It runs even
 *      when the socket is healthy, at a slow interval, because a socket can
 *      miss a frame and a board that has silently drifted is worse than one
 *      that is a few seconds stale.
 */

import { useCallback, useEffect, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { FleetMap, type MapJob, type MapRider } from "@/components/map/fleet-map";
import { Panel, EmptyState, StatCard, relativeTime } from "@/components/console/ui";
import { Button, QuietButton, Notice } from "@/components/ui";
import { Icon } from "@/components/icons";
import { ApiError, fleetApi } from "@/lib/fleet-api";
import { applyEvent, EMPTY_BOARD, type BoardState } from "@/lib/live/board-state";
import { useFleetSocket } from "@/lib/live/use-fleet-socket";
import { useLiveQuery, POLL_ELSEWHERE } from "@/lib/live/use-live-query";
import { onSessionLost } from "@/lib/console-session";

/** Slow, because the socket is doing the real work. This is the safety net. */
const RESYNC_MS = 20_000;

export function Board() {
  const router = useRouter();
  const pathname = usePathname();
  const [live, setLive] = useState<BoardState | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<string | null>(null);

  const polled = useLiveQuery<BoardState>({
    fetcher: fleetApi.board,
    intervals: { foreground: RESYNC_MS, background: POLL_ELSEWHERE },
    // A session revoked from another browser is discovered here, on the next
    // poll — the property the opaque-session design exists for, and the first
    // place in the product where it is visible.
    onAuthError: onSessionLost(router.replace, pathname),
  });

  // The socket patches whatever the last poll gave us. A re-poll replaces the
  // whole thing, which is what makes drift self-correcting.
  const state = live ?? polled.data ?? EMPTY_BOARD;

  useFleetSocket(
    useCallback((event) => {
      setLive((current) => applyEvent(current ?? EMPTY_BOARD, event));
    }, []),
  );

  // A fresh poll wins over accumulated patches — which is what makes socket
  // drift self-correcting rather than permanent.
  useEffect(() => {
    if (polled.data) setLive(polled.data);
  }, [polled.lastUpdated]); // eslint-disable-line react-hooks/exhaustive-deps

  const idle = state.riders.filter((r) => !r.delivery_id);
  const unassigned = state.jobs.filter((j) => j.status === "pending");

  const mapRiders: MapRider[] = state.riders.map((r) => ({
    id: r.user_id,
    name: r.name,
    lat: r.lat,
    lng: r.lng,
    deliveryId: r.delivery_id,
  }));
  const mapJobs: MapJob[] = state.jobs.map((j) => ({
    id: j.id,
    lat: j.pickup_lat,
    lng: j.pickup_lng,
    assigned: j.rider_id !== null,
  }));

  async function act(label: string, run: () => Promise<unknown>) {
    setBusy(label);
    setError(null);
    try {
      await run();
      await polled.refresh();
    } catch (caught) {
      setError(
        caught instanceof ApiError ? caught.message : "Something went wrong.",
      );
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="space-y-6">
      <div className="grid gap-3 sm:grid-cols-3">
        <StatCard icon="bike" label="Riders online" value={state.riders.length} />
        <StatCard
          icon="signal"
          label="Free right now"
          value={idle.length}
          tone="signal"
          sub="Riders you can give work to"
        />
        <StatCard
          icon="package"
          label="Waiting for a rider"
          value={unassigned.length}
          tone={unassigned.length > 0 ? "warn" : "neutral"}
        />
      </div>

      {error && <Notice tone="error">{error}</Notice>}

      {!state.live_positions && (
        <Notice tone="info">
          Live positions are unavailable, so the map is showing the last known
          places. The job list is current.
        </Notice>
      )}

      <div className="grid gap-6 lg:grid-cols-[1fr_22rem]">
        <FleetMap riders={mapRiders} jobs={mapJobs} />

        <div className="space-y-6">
          <Panel title="Free riders" description={`${idle.length} on shift with no job`}>
            {idle.length === 0 ? (
              <EmptyState
                icon="bike"
                title="Nobody free"
                body="Every rider on shift is carrying something."
              />
            ) : (
              <ul className="divide-y divide-border">
                {idle.map((rider) => (
                  <li
                    key={rider.user_id}
                    className="flex items-center justify-between gap-3 py-3"
                  >
                    <div className="min-w-0">
                      <p className="truncate text-small font-bold text-ink">
                        {rider.name ?? "Unnamed rider"}
                      </p>
                      <p className="truncate text-micro text-muted">
                        {rider.vehicle ?? "No vehicle recorded"}
                      </p>
                    </div>
                    <QuietButton
                      onClick={() =>
                        setSelected(selected === rider.user_id ? null : rider.user_id)
                      }
                    >
                      {selected === rider.user_id ? "Selected" : "Select"}
                    </QuietButton>
                  </li>
                ))}
              </ul>
            )}
          </Panel>

          <Panel title="Waiting" description={`${unassigned.length} with no rider yet`}>
            {unassigned.length === 0 ? (
              <EmptyState
                icon="package"
                title="Nothing waiting"
                body="Every job has a rider."
              />
            ) : (
              <ul className="divide-y divide-border">
                {unassigned.map((job) => (
                  <li key={job.id} className="space-y-2 py-3">
                    <p className="truncate text-small font-bold text-ink">
                      {job.dropoff_address}
                    </p>
                    <p className="truncate text-micro text-muted">
                      {job.recipient_name} · {relativeTime(job.created_at)}
                    </p>
                    <Button
                      disabled={!selected || busy !== null}
                      busy={busy === job.id}
                      onClick={() =>
                        selected &&
                        act(job.id, () => fleetApi.assign(job.id, selected))
                      }
                    >
                      {selected ? "Assign to selected rider" : "Pick a rider first"}
                    </Button>
                  </li>
                ))}
              </ul>
            )}
          </Panel>
        </div>
      </div>

      <Panel title="On the road" description="Jobs a rider is carrying">
        <ul className="divide-y divide-border">
          {state.jobs
            .filter((j) => j.rider_id)
            .map((job) => (
              <li
                key={job.id}
                className="flex flex-wrap items-center justify-between gap-3 py-3"
              >
                <div className="min-w-0">
                  <p className="truncate text-small font-bold text-ink">
                    {job.dropoff_address}
                  </p>
                  <p className="truncate text-micro text-muted">
                    {job.rider_name ?? "Assigned"} · {job.status.replace("_", " ")}
                  </p>
                </div>
                <div className="flex gap-2">
                  <QuietButton
                    disabled={busy !== null}
                    onClick={() => act(job.id, () => fleetApi.unassign(job.id))}
                  >
                    <Icon name="chevronLeft" size={16} strokeWidth={2} />
                    Take off rider
                  </QuietButton>
                </div>
              </li>
            ))}
        </ul>
      </Panel>
    </div>
  );
}
