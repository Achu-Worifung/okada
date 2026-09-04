"use client";

/**
 * The board's map: every rider in the fleet, and every job waiting for one.
 *
 * The tracking map draws one trip. This draws an operation, and the difference
 * that matters is not the count — it is that **an idle rider is the most useful
 * mark on the screen**. A dispatcher looking at this is asking "who can I give
 * this job to", so a rider with no work is drawn distinctly rather than
 * uniformly with the busy ones.
 *
 * Marks are patched rather than rebuilt between renders. A fleet heartbeating
 * every few seconds would otherwise tear down and recreate every overlay
 * several times a minute, which flickers and drops the pan the dispatcher just
 * made.
 */

import { useEffect, useRef } from "react";
import {
  createMarkOverlay,
  MAP_STYLE,
  useGoogleMaps,
  type GMap,
  type LatLngLiteral,
} from "@/components/map/google";

export type MapRider = LatLngLiteral & {
  id: string;
  name: string | null;
  /** Null means idle — and idle is the interesting case. */
  deliveryId: string | null;
};

export type MapJob = LatLngLiteral & { id: string; assigned: boolean };

const MAP_HEIGHT = "h-[420px] lg:h-[560px]";

/** Accra. Where the map opens before it knows where anybody is. */
const FALLBACK_CENTRE = { lat: 5.6037, lng: -0.187 };

export function FleetMap({
  riders,
  jobs,
  onSelectRider,
}: {
  riders: MapRider[];
  jobs: MapJob[];
  onSelectRider?: (riderId: string) => void;
}) {
  const state = useGoogleMaps();

  if (state === "unavailable") {
    // Not an error and not a placeholder. The board's rider and job lists say
    // everything the map does; a key is a deployment choice, and after Slice 6
    // deliberately took Google off the default path, a console that demanded
    // one would have quietly put it back.
    return null;
  }
  if (state === "loading") {
    return (
      <div
        className={`animate-pulse rounded-card border border-border bg-soft ${MAP_HEIGHT}`}
        aria-hidden="true"
      />
    );
  }
  return <LiveFleetMap riders={riders} jobs={jobs} onSelectRider={onSelectRider} />;
}

type Overlay = ReturnType<typeof createMarkOverlay>;

function LiveFleetMap({
  riders,
  jobs,
  onSelectRider,
}: {
  riders: MapRider[];
  jobs: MapJob[];
  onSelectRider?: (riderId: string) => void;
}) {
  const hostRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<GMap>(null);
  // Keyed by id so a moved rider updates in place. A Map rather than an array
  // because the board's whole job is answering "where is *this* rider now".
  const riderMarks = useRef(new Map<string, Overlay>());
  const jobMarks = useRef(new Map<string, Overlay>());
  /** What kind each rider's mark was last drawn as. A ref, not a module
   *  constant: two boards in one process (a test, a fast refresh) must not
   *  share it, and it must die with the component. */
  const riderKinds = useRef(new Map<string, string>());
  const fittedRef = useRef(false);

  useEffect(() => {
    if (!hostRef.current || mapRef.current) return;
    mapRef.current = new window.google.maps.Map(hostRef.current, {
      center: FALLBACK_CENTRE,
      zoom: 12,
      styles: MAP_STYLE,
      disableDefaultUI: true,
      zoomControl: true,
      gestureHandling: "cooperative",
      clickableIcons: false,
    });

    const marks = riderMarks.current;
    const jobs = jobMarks.current;
    return () => {
      marks.forEach((m) => m.destroy());
      marks.clear();
      jobs.forEach((m) => m.destroy());
      jobs.clear();
      mapRef.current = null;
      fittedRef.current = false;
    };
  }, []);

  // Riders. Patched in place — see the note at the top of the file.
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const marks = riderMarks.current;
    const kinds = riderKinds.current;

    for (const rider of riders) {
      const kind = rider.deliveryId ? "rider" : "rider-idle";
      let mark = marks.get(rider.id);
      // A rider who picks up a job changes what they *are* on this map, so the
      // overlay is replaced rather than moved: a mark's kind is baked into its
      // DOM when it is created.
      if (mark && kinds.get(rider.id) !== kind) {
        mark.destroy();
        marks.delete(rider.id);
        mark = undefined;
      }
      if (!mark) {
        mark = createMarkOverlay(map, kind);
        marks.set(rider.id, mark);
        kinds.set(rider.id, kind);
      }
      mark.set({ lat: rider.lat, lng: rider.lng });
    }

    // Riders who signed off.
    for (const [id, mark] of marks) {
      if (!riders.some((r) => r.id === id)) {
        mark.destroy();
        marks.delete(id);
        kinds.delete(id);
      }
    }

    // Frame the fleet once, then leave the view alone: re-fitting on every
    // heartbeat would yank the map out from under a dispatcher mid-drag.
    if (!fittedRef.current && (riders.length || jobs.length)) {
      const bounds = new window.google.maps.LatLngBounds();
      riders.forEach((r) => bounds.extend(r));
      jobs.forEach((j) => bounds.extend({ lat: j.lat, lng: j.lng }));
      map.fitBounds(bounds, 64);
      fittedRef.current = true;
    }
  }, [riders, jobs]);

  // Jobs waiting for somebody.
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const marks = jobMarks.current;
    for (const job of jobs) {
      let mark = marks.get(job.id);
      if (!mark) {
        mark = createMarkOverlay(map, job.assigned ? "waypoint" : "job");
        marks.set(job.id, mark);
      }
      mark.set({ lat: job.lat, lng: job.lng });
    }
    for (const [id, mark] of marks) {
      if (!jobs.some((j) => j.id === id)) {
        mark.destroy();
        marks.delete(id);
      }
    }
  }, [jobs]);

  return (
    <div
      ref={hostRef}
      className={`overflow-hidden rounded-card border border-border ${MAP_HEIGHT}`}
      role="application"
      aria-label={`Live map: ${riders.length} riders, ${jobs.length} jobs`}
      onClick={() => onSelectRider?.("")}
    />
  );
}
