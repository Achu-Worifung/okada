/* eslint-disable @typescript-eslint/no-explicit-any --
 * Polyline and LatLng come from the runtime-loaded SDK; see
 * components/map/google.ts for why there are no types to use. */
"use client";

/**
 * The live map on the tracking page — the rider's dot moving between the pickup
 * and the drop, drawn with the Google Maps JS SDK.
 *
 * **The map is optional.** The site ships no map dependency (nothing is added to
 * package.json); the SDK is fetched at runtime from the key in
 * `NEXT_PUBLIC_GOOGLE_MAPS_API_KEY`. With no key configured — or if the script
 * is blocked, rejected, or simply never arrives — `useGoogleMaps` reports
 * `"unavailable"` and the tracking page renders exactly what it did before this
 * file existed: the stepper, the route card and the timeline, which already say
 * everything the map does in words. A missing key is a deployment choice, not an
 * error, so nothing is logged and no placeholder is shown.
 *
 * The effects below depend on `routeKey`/`riderKey` — strings built from the
 * coordinates — rather than on the objects themselves. That is deliberate and
 * is why they carry exhaustive-deps exemptions: the tracking page polls, so
 * the objects are new on every response while the numbers usually are not,
 * and depending on the objects would rebuild the whole route on a poll that
 * changed nothing.
 *
 * Marks are drawn as `OverlayView` DOM nodes rather than SDK markers so they
 * follow the design tokens (and so the page needs no cloud Map ID — the tile
 * styling below is the single source of truth, exactly as the Flutter app does
 * it in `core/theme/map_style.dart`).
 */

import { useEffect, useMemo, useRef } from "react";
import type { PublicTracking } from "@/lib/api";
import {
  createMarkOverlay,
  MAP_STYLE,
  useGoogleMaps,
  type GMap,
  type LatLngLiteral,
  type MarkKind,
} from "@/components/map/google";


/* ------------------------------------------------------------------ map ---- */

type RoutePoint = LatLngLiteral & { kind: MarkKind; label?: string };

/** Pickup → each stop in visiting order → the final drop: the shape of the trip.
 *  A single-drop delivery is simply the two ends. */
function routePoints(data: PublicTracking): RoutePoint[] {
  const stops = [...data.stops].sort((a, b) => a.sequence - b.sequence);
  return [
    { lat: data.pickup_lat, lng: data.pickup_lng, kind: "origin" },
    ...stops.map((stop, i) => ({
      lat: stop.dropoff_lat,
      lng: stop.dropoff_lng,
      kind: "waypoint" as const,
      label: String(i + 1),
    })),
    {
      lat: data.dropoff_lat,
      lng: data.dropoff_lng,
      kind: "destination" as const,
      // On a multi-drop trip the final drop is numbered like the rest.
      label: stops.length ? String(stops.length + 1) : undefined,
    },
  ];
}

function riderPoint(data: PublicTracking): LatLngLiteral | null {
  const { rider } = data;
  if (!rider || rider.lat == null || rider.lng == null) return null;
  return { lat: rider.lat, lng: rider.lng };
}

/* Height lives here so the map and the space held for it can never disagree. */
const MAP_HEIGHT = "h-[300px] sm:h-[340px]";

/**
 * The map slot on the tracking page: the map itself, the space held while the
 * SDK is in flight, or nothing at all where no key is configured.
 *
 * Holding the space matters — the slot sits above the stepper, so appearing a
 * second late would shove the whole page down under the reader's eyes.
 */
export function TrackingMap({ data }: { data: PublicTracking }) {
  const state = useGoogleMaps();
  if (state === "unavailable") return null;
  if (state === "loading") {
    return (
      <div
        className={`mt-4 animate-pulse rounded-card border border-border bg-soft ${MAP_HEIGHT}`}
        aria-hidden="true"
      />
    );
  }
  return <LiveMap data={data} />;
}

function LiveMap({ data }: { data: PublicTracking }) {
  const hostRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<GMap>(null);
  const marksRef = useRef<ReturnType<typeof createMarkOverlay>[]>([]);
  const riderRef = useRef<ReturnType<typeof createMarkOverlay> | null>(null);
  const lineRef = useRef<any>(null);
  const fittedRef = useRef(false);

  const route = useMemo(() => routePoints(data), [data]);
  const rider = riderPoint(data);
  // Primitives, so the effects below re-run on a moved rider, not on every poll
  // that returned the same numbers.
  const riderKey = rider ? `${rider.lat},${rider.lng}` : "";
  const routeKey = route.map((p) => `${p.lat},${p.lng}`).join("|");

  // Create the map once.
  useEffect(() => {
    if (!hostRef.current || mapRef.current) return;
    const maps = window.google.maps;
    mapRef.current = new maps.Map(hostRef.current, {
      center: route[0],
      zoom: 13,
      styles: MAP_STYLE,
      disableDefaultUI: true,
      zoomControl: true,
      // Never swallow a page scroll: on touch the map pans with two fingers,
      // on desktop the wheel needs ctrl/⌘ — the SDK explains this itself.
      gestureHandling: "cooperative",
      clickableIcons: false,
    });

    lineRef.current = new maps.Polyline({
      map: mapRef.current,
      path: route,
      geodesic: true,
      strokeColor: "#0a0a0a",
      strokeOpacity: 0.32,
      strokeWeight: 3,
    });

    return () => {
      marksRef.current.forEach((m) => m.destroy());
      marksRef.current = [];
      riderRef.current?.destroy();
      riderRef.current = null;
      lineRef.current?.setMap(null);
      lineRef.current = null;
      mapRef.current = null;
      fittedRef.current = false;
    };
    // Mount-only: later route changes are handled by the effect below.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // The route line and its marks. Rebuilt rather than patched: the shape only
  // changes when the trip itself does (a drop added or its address corrected),
  // and the point count can change with it.
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    lineRef.current?.setPath(route);
    marksRef.current.forEach((mark) => mark.destroy());
    marksRef.current = route.map((point) => {
      const mark = createMarkOverlay(map, point.kind, point.label);
      mark.set(point);
      return mark;
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [routeKey]);

  // The rider dot: created when the first fix arrives, removed when it stops.
  useEffect(() => {
    if (!mapRef.current) return;
    if (!rider) {
      riderRef.current?.destroy();
      riderRef.current = null;
      return;
    }
    riderRef.current ??= createMarkOverlay(mapRef.current, "rider");
    riderRef.current.set(rider);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [riderKey]);

  // Frame everything once, then leave the camera alone — refitting on each poll
  // would yank the view back every few seconds from wherever the reader panned.
  useEffect(() => {
    if (!mapRef.current || fittedRef.current) return;
    const maps = window.google.maps;
    const bounds = new maps.LatLngBounds();
    [...route, ...(rider ? [rider] : [])].forEach(({ lat, lng }) =>
      bounds.extend({ lat, lng }),
    );
    mapRef.current.fitBounds(bounds, { top: 56, right: 40, bottom: 40, left: 40 });
    fittedRef.current = true;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [routeKey, riderKey]);

  return (
    <div className="mt-4 overflow-hidden rounded-card border border-border">
      <div
        ref={hostRef}
        className={`w-full bg-map-base ${MAP_HEIGHT}`}
        // A named region, not role="img": the zoom controls inside are
        // focusable, and role="img" would hide them from assistive tech while
        // leaving them in the tab order. Nothing here is information the page
        // doesn't also state in words, so a reader can skip the region whole.
        role="region"
        aria-label={
          rider
            ? `Map showing the rider between ${data.pickup_address} and ${data.dropoff_address}.`
            : `Map of the route from ${data.pickup_address} to ${data.dropoff_address}.`
        }
      />
      <p className="flex items-center gap-2 border-t border-border bg-surface px-4 py-2.5 text-micro text-muted">
        {rider ? (
          <>
            <span className="h-2 w-2 flex-none rounded-full bg-signal" />
            The green dot is your rider, updated as they move.
          </>
        ) : (
          <>
            <span className="h-2 w-2 flex-none rounded-full bg-border" />
            Your rider will appear here once they&rsquo;re on the way.
          </>
        )}
      </p>
    </div>
  );
}
